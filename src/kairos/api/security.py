"""API-key auth and per-key token-bucket rate limiting.

In-process buckets are correct for one replica. With N replicas behind a
load balancer, move the bucket to Redis (``INCR`` + ``EXPIRE`` or a Lua
token bucket) so the limit is global – documented in scaling.md.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from typing import Protocol, runtime_checkable

from fastapi import Header, HTTPException, Request, status

from kairos.api.keystore import Principal


@runtime_checkable
class Limiter(Protocol):
    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, float]: ...


class TokenBucket:
    def __init__(self, rate_per_min: int) -> None:
        self.capacity = float(rate_per_min)
        self.refill_per_s = rate_per_min / 60.0
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._state.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill_per_s)
            if tokens >= cost:
                self._state[key] = (tokens - cost, now)
                return True, 0.0
            self._state[key] = (tokens, now)
            return False, (cost - tokens) / self.refill_per_s


def key_id(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:12]  # never log raw keys


def _env_principal(request: Request, secret: str) -> Principal | None:
    settings = request.app.state.system.settings
    if settings.env == "prod":
        return None
    scopes: set[str] = set()
    groups = (
        (settings.api_keys, "read"),
        (settings.admin_api_keys, "admin"),
        (settings.approver_api_keys, "approve"),
    )
    for keys, scope in groups:
        if any(hmac.compare_digest(secret, candidate) for candidate in keys):
            scopes.update({"read", scope})
    if not scopes:
        return None
    identity = key_id(secret)
    return Principal(identity, "default", frozenset(scopes), identity)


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
    elif x_api_key:
        store = getattr(request.app.state, "keystore", None)
        if store is not None:
            principal = store.verify(x_api_key, required_scope=None)
        if principal is None:
            principal = _env_principal(request, x_api_key)
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or invalid credentials")
    if required_scope not in principal.scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"{required_scope} scope required")

    # Agent calls cost more than lookups: weight the bucket by route.
    cost = 5.0 if request.url.path.startswith("/v1/agent") else 1.0
    ok, retry = request.app.state.limiter.allow(principal.id, cost)
    if not ok:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "rate limit exceeded",
            headers={"Retry-After": str(int(retry) + 1)},
        )
    return principal


def require_api_key(
    request: Request,
    x_api_key: str | None = Header(None),
    authorization: str | None = Header(None),
) -> Principal:
    return _authenticate(request, x_api_key, authorization, "read")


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
