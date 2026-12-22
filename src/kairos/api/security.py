"""API-key auth and token-bucket rate limiting per principal and per tenant.

In-process buckets are correct for one replica. With N replicas behind a
load balancer, set ``KAIROS_LIMITER_BACKEND=redis`` so the limit is global.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from dataclasses import replace
from typing import Protocol, runtime_checkable

from fastapi import Header, HTTPException, Request, status

from kairos.api.keystore import Principal
from kairos.tenancy import DEFAULT_TENANT, InvalidTenant, validate_tenant_id
from kairos.workspaces import DEMO_TENANT, workspace_name


@runtime_checkable
class Limiter(Protocol):
    def allow(
        self, key: str, cost: float = 1.0, rate_per_min: int | None = None
    ) -> tuple[bool, float]:
        """``rate_per_min`` overrides the default rate for this key (tenant quotas)."""
        ...


class TokenBucket:
    def __init__(self, rate_per_min: int) -> None:
        self.capacity = float(rate_per_min)
        self.refill_per_s = rate_per_min / 60.0
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(
        self, key: str, cost: float = 1.0, rate_per_min: int | None = None
    ) -> tuple[bool, float]:
        capacity = self.capacity if rate_per_min is None else float(rate_per_min)
        refill = self.refill_per_s if rate_per_min is None else rate_per_min / 60.0
        now = time.monotonic()
        with self._lock:
            tokens, last = self._state.get(key, (capacity, now))
            tokens = min(capacity, tokens + (now - last) * refill)
            if tokens >= cost:
                self._state[key] = (tokens - cost, now)
                return True, 0.0
            self._state[key] = (tokens, now)
            return False, (cost - tokens) / refill


def key_id(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:12]  # never log raw keys


def _env_principal(request: Request, secret: str) -> Principal | None:
    settings = request.app.state.system.settings
    if settings.env == "prod":
        return None
    scopes: set[str] = set()
    groups = (
        (settings.api_keys, "plan"),
        (settings.read_only_api_keys, "read"),
        (settings.admin_api_keys, "admin"),
        (settings.approver_api_keys, "approve"),
    )
    for keys, scope in groups:
        if any(hmac.compare_digest(secret, candidate) for candidate in keys):
            scopes.update({"read", scope})
    if not scopes:
        return None
    identity = key_id(secret)
    tenant = getattr(settings, "tenant_id", DEFAULT_TENANT)
    return Principal(identity, tenant, frozenset(scopes), identity)


def _authenticate(
    request: Request,
    x_api_key: str | None,
    authorization: str | None,
    required_scope: str,
) -> Principal:
    principal = None
    if authorization and authorization.startswith("Bearer "):
        verifier = getattr(request.app.state, "jwt_verifier", None)
        if verifier is not None:
            try:
                principal = verifier.verify(authorization.removeprefix("Bearer ").strip())
            except ValueError:
                principal = None
    elif authorization or x_api_key:
        if authorization:
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "kairoskey" or not token:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unsupported credentials")
            x_api_key = token
        assert x_api_key
        store = getattr(request.app.state, "keystore", None)
        if store is not None:
            principal = store.verify(x_api_key, required_scope=None)
        if principal is None:
            principal = _env_principal(request, x_api_key)
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or invalid credentials")
    settings = request.app.state.system.settings
    if request.headers.get("X-Kairos-Workspace") == "demo":
        if "read" not in principal.scopes or not getattr(settings, "demo_data_dir", None):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "sample workspace is unavailable")
        principal = replace(principal, tenant_id=DEMO_TENANT, scopes=frozenset({"read"}), demo=True)
    elif principal.personal_tenant:
        tenant = principal.personal_tenant
        name = workspace_name(settings.for_tenant(tenant).tenant_dir)
        scopes = frozenset({"read", "admin"}) if name else frozenset({"read"})
        principal = replace(principal, tenant_id=tenant, scopes=scopes, workspace_name=name)
    if principal.tenant_id == DEMO_TENANT and not principal.demo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "select the sample workspace explicitly")
    if required_scope not in principal.scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"{required_scope} scope required")

    try:
        validate_tenant_id(principal.tenant_id)
    except InvalidTenant as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "invalid tenant") from exc

    # Agent calls cost more than lookups: weight the bucket by route.
    cost = 5.0 if request.url.path.startswith("/v1/agent") else 1.0
    limiter = request.app.state.limiter
    ok, retry = limiter.allow(f"{principal.tenant_id}:{principal.id}", cost)
    if not ok:
        raise _too_many("rate limit exceeded", retry)
    quotas = getattr(request.app.state.system.settings, "tenant_quotas", {})
    quota = quotas.get(principal.tenant_id)
    if quota is not None and quota.rate_limit_per_min is not None:
        ok, retry = limiter.allow(
            f"tenant:{principal.tenant_id}", cost, rate_per_min=quota.rate_limit_per_min
        )
        if not ok:
            raise _too_many("tenant rate limit exceeded", retry)
    return principal


def _too_many(detail: str, retry: float) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS, detail, headers={"Retry-After": str(int(retry) + 1)}
    )


def require_api_key(
    request: Request,
    x_api_key: str | None = Header(None),
    authorization: str | None = Header(None),
) -> Principal:
    return _authenticate(request, x_api_key, authorization, "read")


def require_planner_key(
    request: Request,
    x_api_key: str | None = Header(None),
    authorization: str | None = Header(None),
) -> Principal:
    return _authenticate(request, x_api_key, authorization, "plan")


def require_admin_key(
    request: Request,
    x_api_key: str | None = Header(None),
    authorization: str | None = Header(None),
) -> Principal:
    """Admin routes (retrain, rollback). A planner key authenticates but is not authorised."""
    return _authenticate(request, x_api_key, authorization, "admin")


def require_approver_key(
    request: Request,
    x_api_key: str | None = Header(None),
    authorization: str | None = Header(None),
) -> Principal:
    """Approve/reject purchase-order proposals. Segregation of duties: a separate key set."""
    return _authenticate(request, x_api_key, authorization, "approve")
