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
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal, TypeVar

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from kairos import __version__
from kairos.agent.analytics import SalesTotalsIn, sales_totals
from kairos.anomaly.detector import recent_anomalies
from kairos.api.admin_routes import router as admin_router
from kairos.api.agent_routes import router as agent_router
from kairos.api.decision_routes import router as decision_router
from kairos.api.dependencies import (
    SkuId,
    StoreId,
    idempotent_write,
    on_query_pool,
    read_system,
    system,
    tenant_systems,
)
from kairos.api.dependencies import (
    admin_system as admin_system,
)
from kairos.api.dependencies import (
    job_store as job_store,
)
from kairos.api.executors import Executors, Saturated
from kairos.api.idempotency import IdempotentCall, build_store
from kairos.api.keystore import JWTVerifier, KeyStore
from kairos.api.middleware import RequestLimitMiddleware
from kairos.api.problems import problem
from kairos.api.schemas import (
    PolicyRequest,
    StressRequest,
    WhatIfRequest,
)
from kairos.api.security import (
    TokenBucket,
)
from kairos.bootstrap import System, build
from kairos.config import Settings, get_settings
from kairos.decisions.ledger import LedgerError, UnknownProposal
from kairos.forecasting.service import NotFound, NotReady
from kairos.inventory.settings import PlanningSettings
from kairos.observability import (
    HTTP_LATENCY,
    configure_logging,
    configure_otel,
    current_traceparent,
    extract_otel_context,
    get_logger,
    new_trace_id,
    span,
    trace,
)
from kairos.workspaces import DEMO_TENANT

log = get_logger(__name__)
T = TypeVar("T")

_TRACE_ID = re.compile(r"[A-Za-z0-9_\-]{1,64}")

def _series_id(value: str) -> str:
    return value.upper() if re.fullmatch(r"(?:s|sku)\d+", value, re.IGNORECASE) else value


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
            admin_emails=getattr(system_settings, "oidc_admin_emails", []),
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


_PUBLIC_SCHEMA = get_settings().env != "prod"

app = FastAPI(
    docs_url="/docs" if _PUBLIC_SCHEMA else None,
    redoc_url="/redoc" if _PUBLIC_SCHEMA else None,
    openapi_url="/openapi.json" if _PUBLIC_SCHEMA else None,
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
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-API-Key",
            "X-Kairos-Workspace",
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


@app.exception_handler(UnknownProposal)
async def _unknown_proposal(_: Request, exc: UnknownProposal) -> JSONResponse:
    return problem(404, "Not found", str(exc))


@app.exception_handler(LedgerError)
async def _ledger_conflict(_: Request, exc: LedgerError) -> JSONResponse:
    return problem(409, "Conflict", str(exc).strip("'\""))


@app.exception_handler(Saturated)
async def _saturated(_: Request, exc: Saturated) -> JSONResponse:
    return JSONResponse({"detail": str(exc)}, status_code=503, headers={"Retry-After": "1"})


@app.get("/healthz", tags=["ops"])
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/readyz", tags=["ops"])
def readyz(request: Request, s: System = Depends(system)) -> JSONResponse:
    """Ready only when the champion and its manifest are reachable in the artifact store."""
    champion = None
    ok = False
    try:
        registry = s.forecasts.registry
        champion = registry.champion()
        if champion is None and getattr(s.settings, "demo_data_dir", None):
            registry = tenant_systems(request.app).get(DEMO_TENANT).forecasts.registry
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
        request, s.forecasts.forecast, _series_id(store_id), _series_id(sku_id), horizon_days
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
        request, s.forecasts.explain, _series_id(store_id), _series_id(sku_id), horizon_days
    )


@app.get("/v1/forecasts/{store_id}", tags=["forecast"])
async def store_forecasts(
    request: Request,
    store_id: StoreId,
    sku_id: Annotated[list[Annotated[str, Query(max_length=16)]], Query(min_length=1, max_length=24)],
    horizon_days: int = Query(28, ge=1, le=90),
    s: System = Depends(read_system),
) -> list[dict[str, Any]]:
    return await on_query_pool(
        request, s.forecasts.forecasts_for_skus, _series_id(store_id), [_series_id(sku) for sku in sku_id], horizon_days
    )


@app.get("/v1/inventory/worklist/{store_id}", tags=["inventory"])
async def worklist(
    request: Request,
    store_id: StoreId,
    service_level: float | None = Query(None, ge=0.5, lt=1.0),
    top_k: int = Query(10, ge=1, le=50),
    s: System = Depends(read_system),
    budget: float | None = Query(None, gt=0),
    offset: int = Query(0, ge=0),
    view: Literal["all", "order", "risk", "healthy"] = "all",
    category: str | None = Query(None, max_length=128),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.reorder_worklist, _series_id(store_id), service_level, top_k, budget,
        offset, view, category,
    )


@app.get("/v1/inventory/status/{store_id}/{sku_id}", tags=["inventory"])
async def inventory_status(
    request: Request, store_id: StoreId, sku_id: SkuId, include_cover: bool = False, s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.inventory_status, _series_id(store_id), _series_id(sku_id), include_cover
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
        request, s.forecasts.what_if_promo, req.store_id, req.sku_id, req.start_date.isoformat() if req.start_date else None, req.days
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


@app.get("/v1/inventory/cost-comparison/{store_id}/{sku_id}", tags=["inventory"])
async def reorder_cost_comparison(
    request: Request, store_id: StoreId, sku_id: SkuId, s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(request, s.forecasts.compare_reorder_cost, _series_id(store_id), _series_id(sku_id))


@app.get("/v1/inventory/settings/{store_id}/{sku_id}", tags=["inventory"])
async def read_planning_settings(
    request: Request, store_id: StoreId, sku_id: SkuId, s: System = Depends(read_system),
) -> PlanningSettings:
    key = (_series_id(store_id), _series_id(sku_id))
    saved = await on_query_pool(request, s.forecasts.policy_settings.list, key[0])
    return saved.get(key, PlanningSettings())


@app.put("/v1/inventory/settings/{store_id}/{sku_id}", tags=["inventory"])
async def write_planning_settings(
    request: Request, store_id: StoreId, sku_id: SkuId, settings: PlanningSettings,
    s: System = Depends(read_system), call: IdempotentCall = Depends(idempotent_write),
) -> Any:
    def operation() -> dict[str, Any]:
        store, sku = _series_id(store_id), _series_id(sku_id)
        rows = s.wh.query("SELECT sku_id FROM fact_inventory WHERE store_id=? AND sku_id=?", [store, sku])
        if rows.empty:
            raise HTTPException(404, f"unknown inventory series {store}/{sku}")
        return s.forecasts.policy_settings.save(store, sku, settings).model_dump()

    return await on_query_pool(request, call.execute, operation)


@app.get("/v1/inventory/network/{sku_id}", tags=["inventory"])
async def network(
    request: Request,
    sku_id: SkuId,
    service_level: float | None = Query(None, ge=0.5, lt=1.0),
    dc_to_store_days: float | None = Query(None, gt=0, le=14),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(
        request, s.forecasts.network_pooling, _series_id(sku_id), service_level, dc_to_store_days
    )


@app.get("/v1/model/health", tags=["forecast"])
async def model_health(
    request: Request,
    top_k: int = Query(5, ge=1, le=50),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(request, s.forecasts.model_health, top_k)


@app.get("/v1/sales/totals", tags=["forecast"])
async def sales_summary(
    request: Request, filters: Annotated[SalesTotalsIn, Query()], s: System = Depends(read_system),
) -> dict[str, Any]:
    return await on_query_pool(request, sales_totals, s.wh, filters)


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
        df = s.wh.sales(_series_id(store_id), _series_id(sku_id))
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
        return {"store_id": _series_id(store_id), "sku_id": _series_id(sku_id), "days": len(rows), "daily": rows}

    return await on_query_pool(request, read)


@app.get("/v1/catalog", tags=["forecast"])
async def catalog(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    """Store and SKU master data with each SKU's supplier terms (read-only)."""

    def read() -> dict[str, Any]:
        result: dict[str, Any] = {"skus": [], "stores": []}
        if s.wh.has_table("dim_store"):
            stores = s.wh.query("SELECT store_id, region, size_factor FROM dim_store ORDER BY store_id")
            result["stores"] = json.loads(stores.to_json(orient="records"))
        if s.wh.has_table("dim_sku") and s.wh.has_table("dim_supplier"):
            skus = s.wh.query(
                "SELECT k.sku_id, k.category, k.supplier_id, p.name AS supplier, k.base_price, k.unit_cost,"
                " k.is_intermittent, p.lead_time_mean_days, p.lead_time_std_days, p.moq_units, p.on_time_rate"
                " FROM dim_sku k LEFT JOIN dim_supplier p USING (supplier_id) ORDER BY k.sku_id"
            )
            result["skus"] = json.loads(skus.to_json(orient="records"))
        return result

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
        if sales.empty:
            if store_id or sku_id:
                raise NotFound("no sales for this store or SKU")
            return {"count": 0, "anomalies": []}
        flags = recent_anomalies(sales, threshold).head(limit).copy()
        flags["date"] = flags["date"].dt.date.astype(str)
        rows = json.loads(flags.round(3).to_json(orient="records"))
        return {"count": len(flags), "anomalies": rows}

    return await on_query_pool(request, operation)



app.include_router(decision_router)
app.include_router(agent_router)
app.include_router(admin_router)
