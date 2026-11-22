"""Kairos REST API.

Thin delivery layer: validation, auth, rate limits, tracing, error mapping.
All behaviour lives in the domain packages, reached through ``bootstrap``.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import math
import threading
import time
from collections.abc import AsyncIterator, Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, TypeVar

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kairos import __version__
from kairos.anomaly.detector import DetectorConfig, detect
from kairos.api.idempotency import IdempotentRoute, build_store
from kairos.api.keystore import build_keystore
from kairos.api.schemas import (
    ChatRequest,
    ChatResponse,
    DecideRequest,
    OutcomeRequest,
    PolicyRequest,
    ProposalRequest,
    StressRequest,
    TrainResponse,
    WhatIfRequest,
)
from kairos.api.security import (
    build_jwt_verifier,
    build_limiter,
    require_admin_key,
    require_api_key,
    require_approver_key,
)
from kairos.bootstrap import System, build
from kairos.config import Settings, get_settings
from kairos.decisions.ledger import LedgerError
from kairos.forecasting.service import NotFound, NotReady
from kairos.llm.client import LLMOverloaded
from kairos.observability import (
    HTTP_LATENCY,
    configure_logging,
    configure_otel,
    current_traceparent,
    get_logger,
    new_trace_id,
    parse_traceparent,
    remote_parent,
    shutdown_otel,
    span,
    trace,
)

log = get_logger(__name__)


class RequestBodyLimitMiddleware:
    """Reject oversized request bodies without buffering them in memory."""

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse({"detail": "request body too large"}, status_code=413)
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length is not None:
            try:
                declared_bytes = int(content_length)
            except ValueError:
                declared_bytes = 0
            if declared_bytes > self.max_body_bytes:
                await self._reject(scope, receive, send)
                return

        received = 0
        oversized = False

        async def limited_receive() -> Message:
            nonlocal oversized, received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body_bytes:
                    oversized = True
                    return {"type": "http.disconnect"}
            return message

        async def limited_send(message: Message) -> None:
            if not oversized:
                await send(message)

        try:
            await self.app(scope, limited_receive, limited_send)
        except Exception:
            if not oversized:
                raise
        if oversized:
            await self._reject(scope, receive, send)


class SecurityHeadersMiddleware:
    """Attach browser security headers to every production HTTP response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["app"].state.system.settings.env != "prod":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                ])
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


T = TypeVar("T")


class Saturated(RuntimeError):
    """A bounded executor has no free thread and no free queue slot. The API answers 503 + Retry-After."""

    retry_after_s = 1.0


class BoundedExecutor:
    """ThreadPoolExecutor with a hard cap on running + waiting jobs, so overload fails fast instead of hanging.

    One pool per kind of work (agent, query, train): a slow agent stream cannot starve a forecast query,
    and training never competes with request handling (E-01).
    """

    def __init__(self, name: str, workers: int, queue: int) -> None:
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"kairos-{name}")
        self._limit = workers + queue
        self._pending = 0
        self._lock = threading.Lock()

    def _done(self, _: Future[Any]) -> None:
        with self._lock:
            self._pending -= 1

    def submit_raw(self, fn: Callable[..., T], *args: Any) -> Future[T]:
        """Run ``fn`` on a pool thread with the caller's context vars (trace ids, OTel parent span)."""
        with self._lock:
            if self._pending >= self._limit:
                raise Saturated("executor saturated")
            self._pending += 1
        try:
            fut = self._pool.submit(contextvars.copy_context().run, fn, *args)
        except BaseException:
            with self._lock:
                self._pending -= 1
            raise
        fut.add_done_callback(self._done)
        return fut

    async def run(self, fn: Callable[..., T], *args: Any) -> T:
        return await asyncio.wrap_future(self.submit_raw(fn, *args))

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)


@dataclass
class Executors:
    agent: BoundedExecutor
    query: BoundedExecutor
    train: BoundedExecutor

    @classmethod
    def build(cls, s: Settings) -> Executors:
        return cls(BoundedExecutor("agent", s.agent_executor_workers, s.agent_executor_queue),
                   BoundedExecutor("query", s.query_executor_workers, s.query_executor_queue),
                   BoundedExecutor("train", s.train_executor_workers, 0))

    def shutdown(self) -> None:
        for ex in (self.agent, self.query, self.train):
            ex.shutdown()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    configure_otel(settings.otlp_endpoint, service_name=settings.otel_service_name)
    if not hasattr(app.state, "system"):  # tests inject their own System
        app.state.system = build(settings)
    app.state.limiter = build_limiter(app.state.system.settings)
    if not hasattr(app.state, "keystore"):  # tests may inject a store
        app.state.keystore = build_keystore(app.state.system.settings)
    if not hasattr(app.state, "jwt"):
        app.state.jwt = build_jwt_verifier(app.state.system.settings)
    app.state.training = asyncio.Lock()
    app.state.executors = Executors.build(app.state.system.settings)
    if not hasattr(app.state, "idempotency"):  # tests may inject a store
        app.state.idempotency = build_store(settings)
    yield
    app.state.executors.shutdown()
    if settings.otlp_endpoint:
        shutdown_otel()  # flush pending spans; tests with an injected exporter keep theirs


app = FastAPI(title="Kairos", version=__version__, lifespan=lifespan,
              description="Supply-chain decision intelligence: forecasts, inventory policy and a grounded copilot.")
app.router.route_class = IdempotentRoute  # honours the Idempotency-Key header on POST routes
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["X-API-Key", "Content-Type", "Idempotency-Key", "X-Trace-Id"],
)


@app.middleware("http")
async def observe(request: Request, call_next: Any) -> Any:
    incoming = request.headers.get("traceparent")
    parsed = parse_traceparent(incoming)
    tid = request.headers.get("x-trace-id") or (parsed[0] if parsed else new_trace_id())
    start = time.perf_counter()
    with trace(tid), remote_parent(incoming), span("http.request", **{"http.method": request.method}) as rec:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", fields={"path": request.url.path})
            response = JSONResponse({"detail": "internal error", "trace_id": tid}, status_code=500)
        route_path = getattr(request.scope.get("route"), "path", "unmatched")
        rec["http.route"] = route_path
        rec["http.status_code"] = response.status_code
        response.headers["traceparent"] = current_traceparent() or (
            f"00-{parsed[0] if parsed else new_trace_id()}-{new_trace_id()[:16]}-01")
    HTTP_LATENCY.labels(route_path, request.method, str(response.status_code)).observe(
        time.perf_counter() - start)
    response.headers["x-trace-id"] = tid
    return response


app.add_middleware(RequestBodyLimitMiddleware, max_body_bytes=get_settings().max_body_bytes)
app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(NotReady)
async def _not_ready(_: Request, exc: NotReady) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.exception_handler(NotFound)
async def _not_found(_: Request, exc: NotFound) -> JSONResponse:
    return JSONResponse({"detail": str(exc).strip("'\"")}, status_code=404)


@app.exception_handler(Saturated)
async def _saturated(_: Request, exc: Saturated) -> JSONResponse:
    return JSONResponse({"detail": "server busy: worker pool is full"}, status_code=503,
                        headers={"Retry-After": str(max(1, math.ceil(exc.retry_after_s)))})


@app.exception_handler(LLMOverloaded)
async def _llm_overloaded(_: Request, exc: LLMOverloaded) -> JSONResponse:
    return JSONResponse({"detail": "server busy: too many chats waiting for the LLM"}, status_code=429,
                        headers={"Retry-After": str(max(1, math.ceil(exc.retry_after_s)))})


@app.exception_handler(LedgerError)
async def _ledger_conflict(_: Request, exc: LedgerError) -> JSONResponse:
    return JSONResponse({"detail": str(exc).strip("'\"")}, status_code=409)


def system(request: Request) -> System:
    sys_: System = request.app.state.system
    return sys_


async def _query(request: Request, fn: Callable[..., T], *args: Any) -> T:
    """Run a warehouse/forecast query on the query executor (bounded; 503 when full)."""
    ex: Executors = request.app.state.executors
    return await ex.query.run(fn, *args)


# ---------------------------------------------------------------- health / ops
@app.get("/healthz", tags=["ops"])
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/readyz", tags=["ops"])
def readyz(s: System = Depends(system)) -> JSONResponse:
    champion = s.forecasts.registry.champion()
    ok = champion is not None
    return JSONResponse({"ready": ok, "champion": champion}, status_code=200 if ok else 503)


@app.get("/metrics", tags=["ops"])
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# ------------------------------------------------------------------ decisions
@app.get("/v1/model", tags=["forecast"])
async def model_card(request: Request, s: System = Depends(system), _: str = Depends(require_api_key)
                     ) -> dict[str, Any]:
    return await _query(request, s.forecasts.model_card)


@app.get("/v1/forecast/{store_id}/{sku_id}", tags=["forecast"])
async def forecast(request: Request, store_id: str, sku_id: str, horizon_days: int = Query(28, ge=1, le=28),
                   s: System = Depends(system), _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.forecast, store_id.upper(), sku_id.upper(), horizon_days)


@app.get("/v1/forecast/{store_id}/{sku_id}/explain", tags=["forecast"])
async def explain(request: Request, store_id: str, sku_id: str, horizon_days: int = Query(28, ge=1, le=28),
                  s: System = Depends(system), _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.explain, store_id.upper(), sku_id.upper(), horizon_days)


@app.get("/v1/inventory/worklist/{store_id}", tags=["inventory"])
async def worklist(request: Request, store_id: str, service_level: float = Query(0.95, ge=0.5, lt=1.0),
                   top_k: int = Query(10, ge=1, le=50), s: System = Depends(system),
                   _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.reorder_worklist, store_id.upper(), service_level, top_k)


@app.post("/v1/inventory/policy", tags=["inventory"])
async def inventory_policy(request: Request, req: PolicyRequest, s: System = Depends(system),
                           _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.inventory_policy, req.store_id, req.sku_id, req.service_level,
                        req.lead_time_override_days)


@app.post("/v1/whatif/promo", tags=["forecast"])
async def what_if(request: Request, req: WhatIfRequest, s: System = Depends(system),
                  _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.what_if_promo, req.store_id, req.sku_id, req.start_date, req.days)


@app.post("/v1/inventory/stress-test", tags=["inventory"])
async def stress_test(request: Request, req: StressRequest, s: System = Depends(system),
                      _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.stress_test, req.store_id, req.sku_id, req.service_level,
                        req.lead_time_delay_days, req.demand_shock_pct)


@app.get("/v1/inventory/network/{sku_id}", tags=["inventory"])
async def network(request: Request, sku_id: str, service_level: float = Query(0.95, ge=0.5, lt=1.0),
                  dc_to_store_days: float | None = Query(None, gt=0, le=14),
                  s: System = Depends(system), _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.network_pooling, sku_id.upper(), service_level, dc_to_store_days)


@app.get("/v1/model/health", tags=["forecast"])
async def model_health(request: Request, top_k: int = Query(5, ge=1, le=50), s: System = Depends(system),
                       _: str = Depends(require_api_key)) -> dict[str, Any]:
    return await _query(request, s.forecasts.model_health, top_k)


# ------------------------------------------------------------- decisions (HITL)
# The copilot only reads the ledger. Humans write it: a planner proposes, a *different*
# approver signs off (four-eyes), outcomes feed lessons. Every event is hash-chained.
@app.post("/v1/decisions/proposals", status_code=201, tags=["decisions"])
def propose(req: ProposalRequest, s: System = Depends(system), kid: str = Depends(require_api_key)
            ) -> dict[str, Any]:
    snapshot = s.forecasts.inventory_policy(req.store_id, req.sku_id, req.service_level)
    if not snapshot["decision"]["should_order"]:
        raise HTTPException(409, f"no order recommended: {snapshot['decision']['rationale']}")
    return s.ledger.propose(snapshot, actor=kid)


@app.get("/v1/decisions/proposals", tags=["decisions"])
def proposals(store_id: str | None = None, sku_id: str | None = None,
              status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
              limit: int = Query(20, ge=1, le=200), s: System = Depends(system),
              _: str = Depends(require_api_key)) -> dict[str, Any]:
    items = s.ledger.find(store_id, sku_id, status, limit)
    return {"count": len(items), "items": items}


@app.get("/v1/decisions/proposals/{proposal_id}", tags=["decisions"])
def proposal(proposal_id: str, s: System = Depends(system), _: str = Depends(require_api_key)) -> dict[str, Any]:
    try:
        return {**s.ledger.get(proposal_id), "audit": s.ledger.audit_log(proposal_id)}
    except LedgerError as e:
        raise HTTPException(404, str(e)) from e


@app.post("/v1/decisions/proposals/{proposal_id}/approve", tags=["decisions"])
def approve(proposal_id: str, req: DecideRequest, s: System = Depends(system),
            kid: str = Depends(require_approver_key)) -> dict[str, Any]:
    return s.ledger.decide(proposal_id, True, actor=kid, qty=req.qty, reason=req.reason)


@app.post("/v1/decisions/proposals/{proposal_id}/reject", tags=["decisions"])
def reject(proposal_id: str, req: DecideRequest, s: System = Depends(system),
           kid: str = Depends(require_approver_key)) -> dict[str, Any]:
    return s.ledger.decide(proposal_id, False, actor=kid, reason=req.reason)


@app.post("/v1/decisions/proposals/{proposal_id}/outcome", tags=["decisions"])
def outcome(proposal_id: str, req: OutcomeRequest, s: System = Depends(system),
            kid: str = Depends(require_api_key)) -> dict[str, Any]:
    return s.ledger.record_outcome(proposal_id, req.actual_demand, actor=kid)


@app.get("/v1/decisions/lessons", tags=["decisions"])
def lessons(store_id: str | None = None, sku_id: str | None = None, s: System = Depends(system),
            _: str = Depends(require_api_key)) -> dict[str, Any]:
    return {"lessons": s.ledger.lessons(store_id, sku_id)}


@app.get("/v1/decisions/audit/verify", tags=["decisions"])
def verify_audit(s: System = Depends(system), _: str = Depends(require_api_key)) -> dict[str, Any]:
    return s.ledger.verify_chain()


@app.get("/v1/anomalies", tags=["anomaly"])
async def anomalies(request: Request, store_id: str | None = None, sku_id: str | None = None,
                    limit: int = Query(20, ge=1, le=200), threshold: float = Query(5.0, ge=2.0, le=20.0),
                    s: System = Depends(system), _: str = Depends(require_api_key)) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        flags = detect(s.wh.sales(store_id, sku_id), DetectorConfig(threshold=threshold)).head(limit)
        flags["date"] = flags["date"].dt.date.astype(str)
        return {"count": len(flags), "anomalies": json.loads(flags.round(3).to_json(orient="records"))}

    return await _query(request, work)


# --------------------------------------------------------------------- agent
@app.post("/v1/agent/chat", response_model=ChatResponse, tags=["agent"])
async def chat(req: ChatRequest, s: System = Depends(system), _: str = Depends(require_api_key)) -> ChatResponse:
    # The LLM wait is async (no thread held); tools run in LangGraph's executor. Hard deadline below.
    try:
        async with asyncio.timeout(s.settings.request_timeout_s):
            res = await s.copilot.aask(req.message, req.session_id)
    except TimeoutError:
        raise HTTPException(504, f"chat exceeded the {s.settings.request_timeout_s:g}s deadline") from None
    return ChatResponse(**{k: v for k, v in res.to_dict().items() if k in ChatResponse.model_fields})


@app.post("/v1/agent/chat/stream", tags=["agent"])
async def chat_stream(request: Request, req: ChatRequest, s: System = Depends(system),
                      _: str = Depends(require_api_key)) -> StreamingResponse:
    """Server-sent events: one event per graph step, then the final result.

    The sync generator runs on the agent executor; events cross to the event loop through a queue, so the
    loop never blocks. A full agent pool fails here, before the response starts, with 503 (E-01).
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Any] = asyncio.Queue()
    stop = threading.Event()  # set when the client goes away; the producer stops at the next event
    end = object()

    def put(item: Any) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # loop already closed (shutdown)
            stop.set()

    def produce() -> None:
        try:
            for ev in s.copilot.stream(req.message, req.session_id):
                if stop.is_set():
                    return
                put(ev)
        except Exception as e:  # reported to the client as an SSE error event
            put(e)
        finally:
            put(end)

    ex: Executors = request.app.state.executors
    ex.agent.submit_raw(produce)

    async def events() -> AsyncIterator[str]:
        try:
            while (item := await queue.get()) is not end:
                if isinstance(item, Exception):
                    err = {"event": "error", "detail": type(item).__name__}
                    yield f"event: error\ndata: {json.dumps(err)}\n\n"
                    break
                yield f"event: {item['event']}\ndata: {json.dumps(item, default=str)}\n\n"
        finally:
            stop.set()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# --------------------------------------------------------------------- admin
@app.post("/v1/admin/train", response_model=TrainResponse, status_code=202, tags=["admin"])
async def trigger_train(request: Request, background: BackgroundTasks, s: System = Depends(system),
                        _: str = Depends(require_admin_key)) -> TrainResponse:
    lock: asyncio.Lock = request.app.state.training
    if lock.locked():
        raise HTTPException(409, "training already running")
    await lock.acquire()  # take it now: checking then acquiring later let two requests both start a run

    async def job() -> None:
        from kairos.forecasting.pipeline import train

        try:
            await request.app.state.executors.train.run(train, s.wh, s.settings)
        finally:
            lock.release()

    background.add_task(job)
    return TrainResponse(accepted=True, detail="training started; poll /v1/model for the new champion")


@app.post("/v1/admin/rollback", tags=["admin"])
async def trigger_rollback(request: Request, s: System = Depends(system), _: str = Depends(require_admin_key)
                           ) -> dict[str, str]:
    """Restore the previous champion and re-serve its forecasts (not just flip the pointer)."""
    from kairos.forecasting.pipeline import rollback

    lock: asyncio.Lock = request.app.state.training
    if lock.locked():
        raise HTTPException(409, "training running; roll back after it finishes")
    async with lock:
        try:
            champion = await request.app.state.executors.train.run(rollback, s.wh, s.settings)
        except (RuntimeError, FileNotFoundError) as e:
            raise HTTPException(409, str(e)) from e
    return {"champion": champion}
