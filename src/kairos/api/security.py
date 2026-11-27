"""Authentication (hashed API keys, OIDC/JWT) and per-principal token-bucket rate limiting (ADR-0027).

``TokenBucket`` is in-process: correct for one replica. With N replicas the limit is global
only with ``RedisTokenBucket`` (``Settings.limiter_backend="redis"``, see ``redis_limiter.py``).
Both satisfy the ``Limiter`` Protocol.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from fastapi import Header, HTTPException, Request, status

from kairos.api.keystore import SCOPES, KeyStore, Principal
from kairos.config import Settings
from kairos.observability import get_logger

log = get_logger("kairos.auth")


class Limiter(Protocol):
    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        """Return (allowed, retry_after_seconds). ``retry_after`` is 0 when allowed."""
        ...


class TokenBucket:
    def __init__(self, rate_per_min: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self.capacity = float(rate_per_min)
        self.refill_per_s = rate_per_min / 60.0
        self._state: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        now = self._clock()
        with self._lock:
            tokens, last = self._state.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.refill_per_s)
            if tokens >= cost:
                self._state[key] = (tokens - cost, now)
                return True, 0.0
            self._state[key] = (tokens, now)
            return False, (cost - tokens) / self.refill_per_s


def build_limiter(settings: Settings, rate_per_min: int | None = None) -> Limiter:
    """The only place a limiter is chosen. Redis is imported only when asked for.

    ``rate_per_min`` overrides ``Settings.rate_limit_per_min`` (used for the per-tenant buckets)."""
    rate = settings.rate_limit_per_min if rate_per_min is None else rate_per_min
    if settings.limiter_backend == "redis":
        from kairos.api.redis_limiter import RedisTokenBucket
        from kairos.infra.redis import make_redis

        assert settings.redis_url is not None
        return RedisTokenBucket(make_redis(settings.redis_url), rate, fail_closed=settings.limiter_fail_closed)
    return TokenBucket(rate)


def key_id(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:12]  # never log raw keys


class JwtVerifier:
    """Verifies a Bearer JWT from an OIDC issuer. Returns a ``Principal``, or ``None`` on ANY fault.

    ``key_for(token)`` returns the verification key for the token (JWKS lookup in production, a fixed key in
    tests). Only the configured asymmetric ``algorithms`` are accepted: ``none`` and ``HS*`` never are.
    ``iss``, ``aud``, ``exp`` and ``sub`` are required.
    """

    def __init__(self, *, issuer: str, audience: str, key_for: Callable[[str], Any], algorithms: list[str],
                 scope_claim: str = "scope", tenant_claim: str = "tenant_id", leeway_s: int = 30) -> None:
        self.issuer, self.audience, self.key_for = issuer, audience, key_for
        self.algorithms = algorithms
        self.scope_claim, self.tenant_claim, self.leeway_s = scope_claim, tenant_claim, leeway_s

    def verify(self, token: str) -> Principal | None:
        import jwt

        try:
            alg = jwt.get_unverified_header(token).get("alg")
            if alg not in self.algorithms:
                return None
            claims = jwt.decode(
                token, self.key_for(token), algorithms=self.algorithms, audience=self.audience,
                issuer=self.issuer, leeway=self.leeway_s,
                options={"require": ["exp", "iss", "aud", "sub"]})
        except Exception as e:  # bad signature, expired, JWKS down, garbage: all mean "not authenticated"
            log.info("jwt rejected", fields={"reason": type(e).__name__})
            return None
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub:
            return None
        raw = claims.get(self.scope_claim, [])
        names = raw.split() if isinstance(raw, str) else [x for x in raw if isinstance(x, str)]
        tenant = claims.get(self.tenant_claim)
        try:
            return Principal(sub, tenant if isinstance(tenant, str) and tenant else "default",
                             frozenset(names) & SCOPES, sub, "jwt")
        except ValueError:  # an unsafe tenant claim (../x, spaces, capitals): fail closed, never normalise
            log.info("jwt rejected", fields={"reason": "invalid tenant claim"})
            return None


def build_jwt_verifier(settings: Settings) -> JwtVerifier | None:
    """JWT auth is on only when ``jwt_issuer`` is set. Signing keys come from the issuer's JWKS (cached)."""
    if not settings.jwt_issuer:
        return None
    assert settings.jwt_audience and settings.jwt_jwks_url
    import jwt

    client = jwt.PyJWKClient(settings.jwt_jwks_url, cache_keys=True, lifespan=settings.jwt_jwks_cache_s)
    return JwtVerifier(issuer=settings.jwt_issuer, audience=settings.jwt_audience,
                       key_for=lambda tok: client.get_signing_key_from_jwt(tok).key,
                       algorithms=list(settings.jwt_algorithms), scope_claim=settings.jwt_scope_claim,
                       tenant_claim=settings.jwt_tenant_claim)


def _env_principal(settings: Settings, secret: str) -> Principal | None:
    """Plain keys from env settings: dev and test only (ADR-0027). In prod this path does not exist."""
    if settings.env == "prod":
        return None
    scopes: set[str] = set()
    for keys, granted in ((settings.api_keys, {"read"}), (settings.admin_api_keys, {"read", "admin"}),
                          (settings.approver_api_keys, {"read", "approve"})):
        if any(hmac.compare_digest(secret, k) for k in keys):
            scopes |= granted
    if not scopes:
        return None
    kid = key_id(secret)
    return Principal(kid, "default", frozenset(scopes), kid, "env")


def authenticate(request: Request, x_api_key: str | None, authorization: str | None) -> Principal:
    """Resolve the caller or raise 401. Sets ``request.state.principal`` (resolved once per request)."""
    cached: Principal | None = getattr(request.state, "principal", None)
    if cached is not None:
        return cached
    state = request.app.state
    settings: Settings = state.system.settings
    principal: Principal | None = None
    if x_api_key:
        keystore: KeyStore | None = getattr(state, "keystore", None)
        principal = keystore.verify(x_api_key) if keystore else None
        principal = principal or _env_principal(settings, x_api_key)
    elif authorization:
        scheme, _, token = authorization.partition(" ")
        verifier: JwtVerifier | None = getattr(state, "jwt", None)
        if scheme.lower() == "bearer" and token and verifier:
            principal = verifier.verify(token.strip())
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or invalid credentials",
                            headers={"WWW-Authenticate": "Bearer"})
    request.state.principal = principal
    return principal


def require_api_key(request: Request, x_api_key: str | None = Header(None),
                    authorization: str | None = Header(None)) -> str:
    """Any authenticated caller with at least one scope. Returns the actor id used for audit and four-eyes."""
    p = authenticate(request, x_api_key, authorization)
    if not p.scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "no kairos scope granted")
    # Agent calls cost more than lookups: weight the bucket by route.
    cost = 5.0 if request.url.path.startswith("/v1/agent") else 1.0
    ok, retry = request.app.state.limiter.allow(p.id, cost)
    if ok:  # a second, shared bucket per tenant: one noisy tenant cannot starve the others (ADR-0030)
        ok, retry = _tenant_allow(request, p, cost)
    if not ok:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "rate limit exceeded",
                            headers={"Retry-After": str(int(retry) + 1)})
    return p.actor


def _tenant_allow(request: Request, p: Principal, cost: float) -> tuple[bool, float]:
    settings: Settings = request.app.state.system.settings
    quota = settings.quota(p.tenant_id) if hasattr(settings, "quota") else None
    if quota is None or quota.rpm <= 0:
        return True, 0.0
    limiters: dict[str, Limiter] | None = getattr(request.app.state, "tenant_limiters", None)
    if limiters is None:
        limiters = request.app.state.tenant_limiters = {}
    lim = limiters.get(p.tenant_id)
    if lim is None:
        lim = limiters.setdefault(p.tenant_id, build_limiter(settings, quota.rpm))
    return lim.allow(f"tenant:{p.tenant_id}", cost)


def _require_scope(request: Request, x_api_key: str | None, authorization: str | None, scope: str,
                   what: str) -> str:
    actor = require_api_key(request, x_api_key, authorization)
    if scope not in request.state.principal.scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"{what} required")
    return actor


def require_admin_key(request: Request, x_api_key: str | None = Header(None),
                      authorization: str | None = Header(None)) -> str:
    """Admin routes (retrain, rollback). A planner key authenticates but is not authorised."""
    return _require_scope(request, x_api_key, authorization, "admin", "admin scope")


def require_approver_key(request: Request, x_api_key: str | None = Header(None),
                         authorization: str | None = Header(None)) -> str:
    """Approve/reject purchase-order proposals. Segregation of duties: a separate scope."""
    return _require_scope(request, x_api_key, authorization, "approve", "approver scope")
