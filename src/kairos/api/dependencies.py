
"""Authenticated tenant systems, request idempotency and shared API workers."""
from __future__ import annotations

import threading
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Annotated, Any, TypeVar

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Request

from kairos.api.executors import Executors
from kairos.api.idempotency import IdempotencyStore, IdempotentCall, build_store, fingerprint
from kairos.api.keystore import Principal
from kairos.api.security import (
    require_admin_key,
    require_api_key,
    require_approver_key,
    require_planner_key,
)
from kairos.bootstrap import System, TenantSystems, TooManyTenants
from kairos.ops.locks import TrainLock, build_train_lock
from kairos.tenancy import RequestContext

T = TypeVar("T")
_lazy = threading.Lock()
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
    if principal.personal_tenant and not (principal.workspace_name or principal.demo):
        raise HTTPException(403, "Create a workspace to access planning data.")
    return _system_for(request, principal)


def session_system(request: Request, principal: Principal = Depends(require_api_key)) -> System:
    # A read of the setup screen must not provision a tenant or open its warehouse.
    if principal.personal_tenant and not (principal.workspace_name or principal.demo):
        return system(request)
    return _system_for(request, principal)


def require_workspace_account(
    principal: Principal = Depends(require_api_key),
) -> Principal:
    if not principal.personal_tenant or principal.demo:
        raise HTTPException(403, "A self-service account is required to create a workspace.")
    return principal


def account_system(
    request: Request, principal: Principal = Depends(require_workspace_account),
) -> System:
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


idempotent_write = _idempotent(require_planner_key)
idempotent_approval = _idempotent(require_approver_key)
idempotent_account = _idempotent(require_workspace_account)
idempotent_admin = _idempotent(require_admin_key)


async def on_query_pool(request: Request, fn: Callable[..., T], *args: Any) -> T:
    return await executors(request.app).query.run(fn, *args)


# ---------------------------------------------------------------- health / ops
