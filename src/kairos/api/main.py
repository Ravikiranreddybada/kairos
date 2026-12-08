"""Kairos REST API.

Thin delivery layer: validation, auth, rate limits, tracing, error mapping.
All behaviour lives in the domain packages, reached through ``bootstrap``.

Blocking work runs on bounded pools (``api.executors``): the event loop only
routes. Every ``/v1`` route gets its ``System`` from an auth dependency, so a
handler cannot reach data without a tenant.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from functools import partial
from typing import Annotated, Any, TypeVar

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from kairos import __version__
from kairos.anomaly.detector import DetectorConfig, detect
from kairos.api.executors import Executors, Saturated
from kairos.api.idempotency import IdempotencyStore, IdempotentCall, build_store, fingerprint
from kairos.api.keystore import JWTVerifier, KeyStore, Principal
from kairos.api.middleware import RequestLimitMiddleware
from kairos.api.problems import problem
from kairos.api.schemas import (
    ChatRequest,
    ChatResponse,
    ConnectorCreateRequest,
    DecideRequest,
    DryRunRequest,
    OutcomeRequest,
    PolicyRequest,
    ProposalRequest,
    StressRequest,
    TenantCreateRequest,
    TrainResponse,
    WhatIfRequest,
)
from kairos.api.security import (
    TokenBucket,
    require_admin_key,
    require_api_key,
    require_approver_key,
)
from kairos.bootstrap import System, TenantSystems, TooManyTenants, build
from kairos.config import Settings, get_settings
from kairos.decisions.ledger import LedgerError
from kairos.forecasting.service import NotFound, NotReady
from kairos.observability import (
    DECISION_FVA,
    HTTP_LATENCY,
    configure_logging,
    configure_otel,
    current_trace_id,
    current_traceparent,
    extract_otel_context,
    get_logger,
    new_trace_id,
    record_chain_check,
    span,
    trace,
)
from kairos.ops.locks import TrainLock, build_train_lock
from kairos.tenancy import RequestContext

log = get_logger(__name__)
T = TypeVar("T")

_TRACE_ID = re.compile(r"[A-Za-z0-9_\-]{1,64}")
_lazy = threading.Lock()  # app.state objects created outside the lifespan (tests, mounts)

StoreId = Annotated[str, Path(max_length=16)]
SkuId = Annotated[str, Path(max_length=16)]
ProposalId = Annotated[str, Path(max_length=64)]


# -------------------------------------------------------------- app-wide state
def executors(app: FastAPI) -> Executors:
    pools: Executors | None = getattr(app.state, "executors", None)
    if pools is None or pools.closed:
        with _lazy:
            pools = getattr(app.state, "executors", None)
            if pools is None or pools.closed:
                pools = Executors.from_settings(app.state.system.settings)
                app.state.executors = pools
    return pools


def tenant_systems(app: FastAPI) -> TenantSystems:
    router: TenantSystems | None = getattr(app.state, "tenants", None)
    if router is None or router.base is not app.state.system:
        with _lazy:
            router = getattr(app.state, "tenants", None)
            if router is None or router.base is not app.state.system:
                router = TenantSystems(app.state.system)
                app.state.tenants = router
    return router


def idempotency_store(app: FastAPI) -> IdempotencyStore:
    store: IdempotencyStore | None = getattr(app.state, "idempotency", None)
    if store is None:
        with _lazy:
            store = getattr(app.state, "idempotency", None)
            if store is None:
                store = build_store(app.state.system.settings)
                app.state.idempotency = store
    return store


def _training_lock(app: FastAPI, tenant_id: str) -> TrainLock:
    """One training or rollback at a time per tenant, across replicas when configured."""
    locks: dict[str, TrainLock] | None = getattr(app.state, "training", None)
    if locks is None:
        locks = app.state.training = {}
    return locks.setdefault(tenant_id, build_train_lock(app.state.system.settings, tenant_id))


def job_store(app: FastAPI) -> Any:
    if not hasattr(app.state, "job_store"):
        from kairos.ops.jobs import JobStore

        app.state.job_store = JobStore()
    return app.state.job_store


def _warm(system: Any, pools: Executors) -> None:
    """Load the champion from the artifact store at start, off the event loop."""
    forecasts = getattr(system, "forecasts", None)
    if forecasts is None:
        return

    def load() -> None:
        try:
            forecasts.model_card()
        except NotReady:
            log.info("no champion yet; not ready until a training run is promoted")
        except Exception:
            log.exception("could not load the champion model")

    pools.query.submit(load)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    if not hasattr(app.state, "system"):  # tests inject their own System
        app.state.system = build(settings)
    system_settings = app.state.system.settings
    configure_otel(getattr(system_settings, "otlp_endpoint", None))
    if getattr(system_settings, "limiter_backend", "memory") == "redis":
        from kairos.api.redis_limiter import RedisTokenBucket
        from kairos.infra.redis import redis_client

        app.state.limiter = RedisTokenBucket(
            redis_client(system_settings.redis_url),
            system_settings.rate_limit_per_min,
            system_settings.limiter_fail_closed,
        )
    else:
        app.state.limiter = TokenBucket(system_settings.rate_limit_per_min)
    if getattr(system_settings, "auth_backend", "env") == "database":
        if not system_settings.pg_dsn:
            raise RuntimeError("KAIROS_PG_DSN is required for database authentication")
        app.state.keystore = KeyStore.postgres(system_settings.pg_dsn)
    if (
        getattr(system_settings, "oidc_issuer", None)
        and getattr(system_settings, "oidc_audience", None)
        and getattr(system_settings, "oidc_jwks_url", None)
    ):
        app.state.jwt_verifier = JWTVerifier(
            system_settings.oidc_issuer,
            system_settings.oidc_audience,
            jwks_url=system_settings.oidc_jwks_url,
        )
    app.state.training = {}
    app.state.draining = False
    app.state.inflight = 0
    concurrency = getattr(
        app.state.system.settings, "llm_max_concurrency", settings.llm_max_concurrency
    )
    app.state.llm_semaphore = asyncio.Semaphore(concurrency)
    # Build the store now so a bad configuration fails at start, not on the first write.
    app.state.idempotency = (
        build_store(system_settings) if isinstance(system_settings, Settings) else None
    )
    app.state.tenants = None
    pools = app.state.executors = Executors.from_settings(system_settings)
    _warm(app.state.system, pools)
    try:
        yield
    finally:
        app.state.draining = True
        grace = getattr(system_settings, "shutdown_grace_s", settings.shutdown_grace_s)
        deadline = time.monotonic() + grace
        while app.state.inflight and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        pools.shutdown()


app = FastAPI(
    title="Kairos",
    version=__version__,
    lifespan=lifespan,
    description="Supply-chain decision intelligence: forecasts, inventory policy and a grounded copilot.",
)

# Middleware added later wraps the earlier ones: limits (inner) -> observe -> CORS (outer),
# so rejected requests are still traced, counted and readable by an allowed browser origin.
app.add_middleware(RequestLimitMiddleware)


@app.middleware("http")
async def observe(request: Request, call_next: Any) -> Any:
    if getattr(request.app.state, "draining", False):
        return problem(503, "Service draining", "retry shortly")
    request.app.state.inflight = getattr(request.app.state, "inflight", 0) + 1
    supplied = request.headers.get("x-trace-id", "")
    tid = supplied if _TRACE_ID.fullmatch(supplied) else new_trace_id()
    start = time.perf_counter()
    with (
        trace(tid),
        span(
            "http.request",
            method=request.method,
            path=request.url.path,
            _otel_context=extract_otel_context(request.headers),
        ),
    ):
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error", fields={"path": request.url.path})
            response = JSONResponse({"detail": "internal error", "trace_id": tid}, status_code=500)
        traceparent = current_traceparent()
    request.app.state.inflight -= 1
    route = request.scope.get("route")
    HTTP_LATENCY.labels(
        getattr(route, "path", "unmatched"), request.method, str(response.status_code)
    ).observe(time.perf_counter() - start)
    response.headers["x-trace-id"] = tid
    if traceparent:
        response.headers["traceparent"] = traceparent
    if request.app.state.system.settings.env == "prod":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


_cors_origins = get_settings().cors_origins
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=False,  # credentials travel in headers, never cookies
        allow_methods=["GET", "POST"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-API-Key",
            "X-Trace-Id",
            "traceparent",
        ],
        expose_headers=["x-trace-id", "traceparent", "retry-after", "idempotency-replayed"],
    )


@app.exception_handler(NotReady)
async def _not_ready(_: Request, exc: NotReady) -> JSONResponse:
    return problem(503, "Service unavailable", str(exc))


@app.exception_handler(NotFound)
async def _not_found(_: Request, exc: NotFound) -> JSONResponse:
    return problem(404, "Not found", str(exc).strip("'\""))


@app.exception_handler(LedgerError)
async def _ledger_conflict(_: Request, exc: LedgerError) -> JSONResponse:
    return problem(409, "Conflict", str(exc).strip("'\""))


@app.exception_handler(Saturated)
async def _saturated(_: Request, exc: Saturated) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=503, headers={"Retry-After": "1"})


# --------------------------------------------------------------- dependencies
def system(request: Request) -> System:
    """The process's own system: health checks only. ``/v1`` routes use the ones below."""
    sys_: System = request.app.state.system
    return sys_


def _system_for(request: Request, principal: Principal) -> System:
    try:
        return tenant_systems(request.app).get(principal.tenant_id)
    except TooManyTenants as exc:
        raise HTTPException(503, str(exc)) from exc


def read_system(request: Request, principal: Principal = Depends(require_api_key)) -> System:
    return _system_for(request, principal)


def approver_system(
    request: Request, principal: Principal = Depends(require_approver_key)
) -> System:
    return _system_for(request, principal)


def admin_system(request: Request, principal: Principal = Depends(require_admin_key)) -> System:
    return _system_for(request, principal)


def _is_platform_tenant(request: Request, s: System) -> bool:
    """Only admins of the process's own tenant may act on other tenants."""
    return bool(s.settings.tenant_id == request.app.state.system.settings.tenant_id)


def _idempotent(auth: Callable[..., Principal]) -> Callable[..., Awaitable[IdempotentCall]]:
    async def dependency(
        request: Request,
        principal: Principal = Depends(auth),
        idempotency_key: str | None = Header(None, min_length=1, max_length=255),
    ) -> IdempotentCall:
        settings = request.app.state.system.settings
        body = await request.body() if idempotency_key else b""
        target = f"{request.url.path}?{request.url.query}"
        return IdempotentCall(
            RequestContext(principal.tenant_id, principal.id, principal.subject),
            idempotency_key,
            fingerprint(request.method, target, body),
            partial(idempotency_store, request.app),
            settings.idempotency_ttl_s,
            settings.idempotency_lock_s,
        )

    return dependency


idempotent_write = _idempotent(require_api_key)
idempotent_approval = _idempotent(require_approver_key)
idempotent_admin = _idempotent(require_admin_key)


async def on_query_pool(request: Request, fn: Callable[..., T], *args: Any) -> T:
    return await executors(request.app).query.run(fn, *args)


# ---------------------------------------------------------------- health / ops
@app.get("/healthz", tags=["ops"])
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/readyz", tags=["ops"])
def readyz(s: System = Depends(system)) -> JSONResponse:
    """Ready only when the champion and its manifest are reachable in the artifact store."""
    champion = None
    ok = False
    try:
        registry = s.forecasts.registry
        champion = registry.champion()
        ok = champion is not None and registry.store.exists(f"runs/{champion}/manifest.json")
    except Exception:
        log.exception("artifact store unreachable")
    body: dict[str, Any] = {"ready": ok, "champion": champion}
    llm_status = getattr(getattr(s.copilot, "llm", None), "status", None)
    if llm_status is not None:
        body["llm"] = llm_status()  # informational: an open breaker degrades, it does not unready
    if (
        getattr(s.settings, "cache_backend", "memory") != "redis"
        and getattr(s.settings, "limiter_backend", "memory") != "redis"
    ):
        body["redis"] = "disabled"
    else:
        try:
            from kairos.infra.redis import redis_client

            redis_client(s.settings.redis_url).ping()
            body["redis"] = "ok"
        except Exception:
            body["redis"] = "down"  # optional Redis must not make the API unready
    return JSONResponse(body, status_code=200 if ok else 503)


@app.get("/metrics", tags=["ops"])
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/admin/tenants", status_code=201, tags=["admin"])
async def create_tenant(
    request: Request,
    req: TenantCreateRequest,
    s: System = Depends(admin_system),
    call: IdempotentCall = Depends(idempotent_admin),
) -> Any:
    if not _is_platform_tenant(request, s):
        raise HTTPException(403, "only a platform admin may create tenants")

    def operation() -> dict[str, Any]:
        from kairos.tenancy import validate_tenant_id

        tenant_id = validate_tenant_id(req.tenant_id)
        configured = dict(s.settings.tenant_regions)
        if req.region:
            configured[tenant_id] = req.region
        # Settings remains the source of truth; register Postgres RLS tenant when available.
        if s.settings.pg_dsn:
            from kairos.infra.pg import register_tenant

            register_tenant(s.settings.pg_dsn, tenant_id)
        store = getattr(request.app.state, "keystore", None)
        key = store.create(tenant_id, {"read", "admin", "approve"}) if store else None
        return {
            "tenant_id": tenant_id,
            "region": req.region,
            "first_key": key.secret if key else None,
            "key_issuance": "database auth required" if key is None else "issued",
        }

    return await on_query_pool(request, call.execute, operation, 201)


@app.post("/v1/admin/connectors", status_code=201, tags=["admin"])
async def register_connector(
    request: Request,
    req: ConnectorCreateRequest,
    s: System = Depends(admin_system),
    call: IdempotentCall = Depends(idempotent_admin),
) -> Any:
    def operation() -> dict[str, Any]:
        connectors = getattr(request.app.state, "connector_configs", {})
        connectors[(s.settings.tenant_id, req.name)] = req.model_dump()
        request.app.state.connector_configs = connectors
        return {
            "registered": req.name,
            "tenant_id": s.settings.tenant_id,
            "secret_ref": req.secret_ref,
        }

    return await on_query_pool(request, call.execute, operation, 201)


@app.post("/v1/admin/ingest/dry-run", tags=["admin"])
async def ingest_dry_run(
    request: Request, req: DryRunRequest, s: System = Depends(admin_system)
) -> dict[str, Any]:
    from kairos.ingest.report import quality_report

    target = s
    if req.tenant_id and req.tenant_id != s.settings.tenant_id:
        if not _is_platform_tenant(request, s):
            raise HTTPException(403, "only a platform admin may inspect another tenant")
        target = tenant_systems(request.app).get(req.tenant_id)
    return await on_query_pool(request, quality_report, target.wh)


# ------------------------------------------------------------------ decisions
@app.get("/v1/model", tags=["forecast"])
async def model_card(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    return await on_query_pool(request, s.forecasts.model_card)


@app.get("/v1/forecast/{store_id}/{sku_id}", tags=["forecast"])
async def forecast(
    request: Request,
    store_id: StoreId,
    sku_id: SkuId,
    horizon_days: int = Query(28, ge=1, le=28),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.forecast, store_id.upper(), sku_id.upper(), horizon_days
    )


@app.get("/v1/forecast/{store_id}/{sku_id}/explain", tags=["forecast"])
async def explain(
    request: Request,
    store_id: StoreId,
    sku_id: SkuId,
    horizon_days: int = Query(28, ge=1, le=28),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.explain, store_id.upper(), sku_id.upper(), horizon_days
    )


@app.get("/v1/inventory/worklist/{store_id}", tags=["inventory"])
async def worklist(
    request: Request,
    store_id: StoreId,
    service_level: float | None = Query(None, ge=0.5, lt=1.0),
    top_k: int = Query(10, ge=1, le=50),
    s: System = Depends(read_system),
    budget: float | None = Query(None, gt=0),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.reorder_worklist, store_id.upper(), service_level, top_k, budget
    )


@app.post("/v1/inventory/policy", tags=["inventory"])
async def inventory_policy(
    request: Request, req: PolicyRequest, s: System = Depends(read_system)
) -> dict[str, Any]:
    return await on_query_pool(
        request,
        s.forecasts.inventory_policy,
        req.store_id,
        req.sku_id,
        req.service_level,
        req.lead_time_override_days,
    )


@app.post("/v1/whatif/promo", tags=["forecast"])
async def what_if(
    request: Request, req: WhatIfRequest, s: System = Depends(read_system)
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.what_if_promo, req.store_id, req.sku_id, req.start_date, req.days
    )


@app.post("/v1/inventory/stress-test", tags=["inventory"])
async def stress_test(
    request: Request, req: StressRequest, s: System = Depends(read_system)
) -> dict[str, Any]:
    return await on_query_pool(
        request,
        s.forecasts.stress_test,
        req.store_id,
        req.sku_id,
        req.service_level,
        req.lead_time_delay_days,
        req.demand_shock_pct,
    )


@app.get("/v1/inventory/network/{sku_id}", tags=["inventory"])
async def network(
    request: Request,
    sku_id: SkuId,
    service_level: float | None = Query(None, ge=0.5, lt=1.0),
    dc_to_store_days: float | None = Query(None, gt=0, le=14),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.network_pooling, sku_id.upper(), service_level, dc_to_store_days
    )


@app.get("/v1/model/health", tags=["forecast"])
async def model_health(
    request: Request,
    top_k: int = Query(5, ge=1, le=50),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(request, s.forecasts.model_health, top_k)


@app.get("/v1/sales/{store_id}/{sku_id}", tags=["forecast"])
async def sales_history(
    request: Request,
    store_id: StoreId,
    sku_id: SkuId,
    days: int = Query(90, ge=7, le=730),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    """Recent daily sales for one series (read-only): the actuals the web UI draws behind a forecast."""

    def read() -> dict[str, Any]:
        df = s.wh.sales(store_id.upper(), sku_id.upper())
        if df.empty:
            raise HTTPException(status_code=404, detail=f"no sales for {store_id}/{sku_id}")
        df = df.tail(days)
        rows = [
            {
                "date": d.date().isoformat(),
                "units_sold": int(u),
                "price": round(float(p), 2),
                "on_promo": bool(pr),
                "stockout": bool(so),
            }
            for d, u, p, pr, so in zip(
                df["date"], df["units_sold"], df["price"], df["on_promo"], df["stockout"], strict=True
            )
        ]
        return {"store_id": store_id.upper(), "sku_id": sku_id.upper(), "days": len(rows), "daily": rows}

    return await on_query_pool(request, read)


@app.get("/v1/catalog", tags=["forecast"])
async def catalog(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    """Store and SKU master data with each SKU's supplier terms (read-only)."""

    def read() -> dict[str, Any]:
        skus = s.wh.query(
            "SELECT k.sku_id, k.category, k.supplier_id, p.name AS supplier, k.base_price, k.unit_cost,"
            " k.is_intermittent, p.lead_time_mean_days, p.lead_time_std_days, p.moq_units, p.on_time_rate"
            " FROM dim_sku k LEFT JOIN dim_supplier p USING (supplier_id) ORDER BY k.sku_id"
        )
        stores = s.wh.query("SELECT store_id, region, size_factor FROM dim_store ORDER BY store_id")
        return {
            "skus": json.loads(skus.to_json(orient="records")),
            "stores": json.loads(stores.to_json(orient="records")),
        }

    return await on_query_pool(request, read)


@app.get("/v1/forecast/accuracy", tags=["forecast"])
async def forecast_accuracy(
    request: Request, s: System = Depends(read_system)
) -> list[dict[str, Any]]:
    def read() -> list[dict[str, Any]]:
        if not s.wh.has_table("forecast_accuracy"):
            return []
        return s.wh.query("SELECT * FROM forecast_accuracy ORDER BY wape").to_dict(orient="records")

    return await on_query_pool(request, read)


# ------------------------------------------------------------- decisions (HITL)
# The copilot only reads the ledger. Humans write it: a planner proposes, a *different*
# approver signs off (four-eyes), outcomes feed lessons. Every event is hash-chained.
# Writes accept an ``Idempotency-Key`` so a retried request happens once.
@app.post("/v1/decisions/proposals", status_code=201, tags=["decisions"])
async def propose(
    request: Request,
    req: ProposalRequest,
    s: System = Depends(read_system),
    principal: Principal = Depends(require_api_key),
    call: IdempotentCall = Depends(idempotent_write),
) -> Any:
    def operation() -> dict[str, Any]:
        snapshot = s.forecasts.inventory_policy(req.store_id, req.sku_id, req.service_level)
        if not snapshot["decision"]["should_order"]:
            raise HTTPException(409, f"no order recommended: {snapshot['decision']['rationale']}")
        return s.ledger.propose(snapshot, actor=principal.subject)

    return await on_query_pool(request, call.execute, operation, 201)


@app.get("/v1/decisions/proposals", tags=["decisions"])
async def proposals(
    request: Request,
    store_id: str | None = Query(None, max_length=16),
    sku_id: str | None = Query(None, max_length=16),
    status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
    limit: int = Query(20, ge=1, le=200),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    items = await on_query_pool(request, s.ledger.find, store_id, sku_id, status, limit)
    return {"count": len(items), "items": items}


@app.get("/v1/decisions/proposals/{proposal_id}", tags=["decisions"])
async def proposal(
    request: Request, proposal_id: ProposalId, s: System = Depends(read_system)
) -> dict[str, Any]:
    def operation() -> dict[str, Any]:
        try:
            return {**s.ledger.get(proposal_id), "audit": s.ledger.audit_log(proposal_id)}
        except LedgerError as e:
            raise HTTPException(404, str(e)) from e

    return await on_query_pool(request, operation)


@app.post("/v1/decisions/proposals/{proposal_id}/approve", tags=["decisions"])
async def approve(
    request: Request,
    proposal_id: ProposalId,
    req: DecideRequest,
    s: System = Depends(approver_system),
    principal: Principal = Depends(require_approver_key),
    call: IdempotentCall = Depends(idempotent_approval),
) -> Any:
    operation = partial(
        s.ledger.decide, proposal_id, True, actor=principal.subject, qty=req.qty, reason=req.reason
    )
    return await on_query_pool(request, call.execute, operation)


@app.post("/v1/decisions/proposals/{proposal_id}/reject", tags=["decisions"])
async def reject(
    request: Request,
    proposal_id: ProposalId,
    req: DecideRequest,
    s: System = Depends(approver_system),
    principal: Principal = Depends(require_approver_key),
    call: IdempotentCall = Depends(idempotent_approval),
) -> Any:
    operation = partial(
        s.ledger.decide, proposal_id, False, actor=principal.subject, reason=req.reason
    )
    return await on_query_pool(request, call.execute, operation)


@app.post("/v1/decisions/proposals/{proposal_id}/outcome", tags=["decisions"])
async def outcome(
    request: Request,
    proposal_id: ProposalId,
    req: OutcomeRequest,
    s: System = Depends(read_system),
    principal: Principal = Depends(require_api_key),
    call: IdempotentCall = Depends(idempotent_write),
) -> Any:
    operation = partial(
        s.ledger.record_outcome, proposal_id, req.actual_demand, actor=principal.subject
    )
    return await on_query_pool(request, call.execute, operation)


@app.get("/v1/decisions/lessons", tags=["decisions"])
async def lessons(
    request: Request,
    store_id: str | None = Query(None, max_length=16),
    sku_id: str | None = Query(None, max_length=16),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return {"lessons": await on_query_pool(request, s.ledger.lessons, store_id, sku_id)}


@app.get("/v1/decisions/fva", tags=["decisions"])
async def fva(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    rows = await on_query_pool(request, s.ledger.fva)
    values = [r["fva_pct"] for r in rows if r["fva_pct"] is not None]
    if values:
        DECISION_FVA.set(sum(values) / len(values))
    return {"fva": rows}


@app.get("/v1/decisions/audit/verify", tags=["decisions"])
async def verify_audit(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    result = await on_query_pool(request, s.ledger.verify_chain)
    record_chain_check(s.settings.tenant_id, bool(result["ok"]))
    return result


@app.get("/v1/anomalies", tags=["anomaly"])
async def anomalies(
    request: Request,
    store_id: str | None = Query(None, max_length=16),
    sku_id: str | None = Query(None, max_length=16),
    limit: int = Query(20, ge=1, le=200),
    threshold: float = Query(5.0, ge=2.0, le=20.0),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    def operation() -> dict[str, Any]:
        sales = s.wh.sales(store_id, sku_id)
        flags = detect(sales, DetectorConfig(threshold=threshold)).head(limit)
        flags["date"] = flags["date"].dt.date.astype(str)
        rows = json.loads(flags.round(3).to_json(orient="records"))
        return {"count": len(flags), "anomalies": rows}

    return await on_query_pool(request, operation)


# --------------------------------------------------------------------- agent
async def _agent_turn(app: FastAPI, fn: Callable[[], T]) -> asyncio.Future[T]:
    """Start ``fn`` on an agent worker. The concurrency slot is freed when it really ends."""
    semaphore: asyncio.Semaphore = app.state.llm_semaphore
    if semaphore.locked():
        raise HTTPException(
            status_code=429, detail="LLM concurrency limit reached", headers={"Retry-After": "1"}
        )
    await semaphore.acquire()
    try:
        work = executors(app).agent.submit(fn)
    except BaseException:
        semaphore.release()
        raise
    future = asyncio.wrap_future(work)

    def finished(done: asyncio.Future[T]) -> None:
        semaphore.release()
        if not done.cancelled():
            done.exception()  # mark retrieved: after a timeout nobody else will

    future.add_done_callback(finished)
    return future


@app.post("/v1/agent/chat", response_model=ChatResponse, tags=["agent"])
async def chat(req: ChatRequest, request: Request, s: System = Depends(read_system)) -> Any:
    turn = await _agent_turn(request.app, partial(s.copilot.ask, req.message, req.session_id))
    try:
        async with asyncio.timeout(s.settings.request_timeout_s):
            res = await asyncio.shield(turn)  # the worker cannot be interrupted, only abandoned
    except TimeoutError:
        return JSONResponse(
            {
                "type": "about:blank",
                "title": "Chat request timed out",
                "status": 504,
                "detail": "The chat request exceeded its deadline.",
            },
            status_code=504,
        )
    return ChatResponse(
        **{k: v for k, v in res.to_dict().items() if k in ChatResponse.model_fields}
    )


def _sse(event: dict[str, Any]) -> str:
    return f"event: {event['event']}\ndata: {json.dumps(event, default=str)}\n\n"


@app.post("/v1/agent/chat/stream", tags=["agent"])
async def chat_stream(
    req: ChatRequest, request: Request, s: System = Depends(read_system)
) -> StreamingResponse:
    """Server-sent events: one event per graph step, then the final result."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    gone = threading.Event()

    def emit(item: str | None) -> None:
        with suppress(RuntimeError):  # the loop closed while we were still working
            loop.call_soon_threadsafe(queue.put_nowait, item)

    def produce() -> None:
        try:
            for event in s.copilot.stream(req.message, req.session_id):
                if gone.is_set():
                    return
                emit(_sse(event))
        except Exception:
            log.exception("chat stream failed")
            emit(
                _sse({"event": "error", "detail": "internal error", "trace_id": current_trace_id()})
            )
        finally:
            emit(None)

    turn = await _agent_turn(request.app, produce)
    turn.add_done_callback(lambda done: queue.put_nowait(None) if done.cancelled() else None)

    async def events() -> AsyncIterator[str]:
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:
            gone.set()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --------------------------------------------------------------------- admin
@app.post("/v1/admin/train", response_model=TrainResponse, status_code=202, tags=["admin"])
async def trigger_train(
    request: Request,
    s: System = Depends(admin_system),
    call: IdempotentCall = Depends(idempotent_admin),
) -> Any:
    async def start() -> TrainResponse:
        from kairos.forecasting.pipeline import train

        lock = _training_lock(request.app, s.settings.tenant_id)
        if not await lock.acquire():
            raise HTTPException(409, "training already running")
        from kairos.ops.jobs import InProcessLauncher

        run = job_store(request.app).create(s.settings.tenant_id)

        def work() -> None:
            try:
                train(s.wh, s.settings, registry=s.forecasts.registry)
            finally:
                asyncio.run(lock.release())

        InProcessLauncher().launch(run, work)
        return TrainResponse(accepted=True, detail="training started", job_id=run.id)

    return await call.execute_async(start, 202)


@app.get("/v1/admin/jobs/{job_id}", tags=["admin"])
async def get_job(job_id: str, request: Request, s: System = Depends(admin_system)) -> Any:
    run = job_store(request.app).get(job_id)
    if run is None or run.tenant_id != s.settings.tenant_id:
        raise HTTPException(404, "job not found")
    return run.__dict__


@app.post("/v1/admin/rollback", tags=["admin"])
async def trigger_rollback(
    request: Request,
    s: System = Depends(admin_system),
    call: IdempotentCall = Depends(idempotent_admin),
) -> Any:
    """Restore the previous champion and re-serve its forecasts (not just flip the pointer)."""

    async def operation() -> dict[str, str]:
        from kairos.forecasting.pipeline import rollback

        lock = _training_lock(request.app, s.settings.tenant_id)
        if not await lock.acquire():
            raise HTTPException(409, "training running; roll back after it finishes")
        try:
            champion = await on_query_pool(
                request, partial(rollback, s.wh, s.settings, registry=s.forecasts.registry)
            )
        except Saturated:
            raise
        except (RuntimeError, FileNotFoundError) as e:
            raise HTTPException(409, str(e)) from e
        finally:
            await lock.release()
        return {"champion": champion}

    return await call.execute_async(operation)
