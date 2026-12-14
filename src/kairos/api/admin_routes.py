"""Tenant onboarding, data ingestion and training jobs."""

from __future__ import annotations

import asyncio
from functools import partial
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from kairos.api.dependencies import (
    _is_platform_tenant,
    _training_lock,
    admin_system,
    idempotent_admin,
    job_store,
    on_query_pool,
    tenant_systems,
)
from kairos.api.executors import Saturated
from kairos.api.idempotency import IdempotentCall
from kairos.api.schemas import (
    ConnectorCreateRequest,
    DryRunRequest,
    TenantCreateRequest,
    TrainResponse,
)
from kairos.bootstrap import System
from kairos.ingest.base import IngestError
from kairos.ingest.upload import CsvUpload, load_upload

router = APIRouter()

@router.post("/v1/admin/tenants", status_code=201, tags=["admin"])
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


@router.post("/v1/admin/connectors", status_code=201, tags=["admin"])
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


@router.post("/v1/admin/ingest/csv", tags=["admin"])
async def ingest_csv(
    request: Request,
    req: CsvUpload,
    s: System = Depends(admin_system),
    call: IdempotentCall = Depends(idempotent_admin),
) -> Any:
    try:
        operation = partial(load_upload, s.wh, req, s.settings.ingest_max_file_bytes)
        return await on_query_pool(request, call.execute, operation)
    except IngestError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/v1/admin/ingest/dry-run", tags=["admin"])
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


# --------------------------------------------------------------------- admin
@router.post("/v1/admin/train", response_model=TrainResponse, status_code=202, tags=["admin"])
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


@router.get("/v1/admin/jobs/{job_id}", tags=["admin"])
async def get_job(job_id: str, request: Request, s: System = Depends(admin_system)) -> Any:
    run = job_store(request.app).get(job_id)
    if run is None or run.tenant_id != s.settings.tenant_id:
        raise HTTPException(404, "job not found")
    return run.__dict__


@router.post("/v1/admin/rollback", tags=["admin"])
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
