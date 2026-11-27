"""``Idempotency-Key`` for mutating POST routes.

Same key + same body -> the first stored response (status and body) is replayed.
Same key + different body -> 422. Same key while the first call still runs -> 409.
Keys are scoped per credential (hash of the API key and the bearer token). Only 2xx responses are stored;
errors release the key so the client can retry. If the store is down the request runs
without protection and a warning is logged (availability over dedup).

Backends: in-memory (default), Redis, Postgres (table ``idempotency_keys``).
"""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from kairos.config import Settings
from kairos.observability import get_logger

log = get_logger("kairos.idempotency")
INFLIGHT_TTL_S = 300.0
State = Literal["new", "replay", "mismatch", "in_progress"]


@dataclass(frozen=True)
class Stored:
    status: int
    body: bytes
    content_type: str


class IdempotencyStore(Protocol):
    def begin(self, scope: str, key: str, fingerprint: str) -> tuple[State, Stored | None]: ...

    def complete(self, scope: str, key: str, fingerprint: str, stored: Stored) -> None: ...

    def release(self, scope: str, key: str) -> None: ...


def fingerprint(method: str, path: str, body: bytes) -> str:
    return hashlib.sha256(method.encode() + b"\0" + path.encode() + b"\0" + body).hexdigest()


def _h(text: str, n: int = 32) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:n]


def credential_scope(x_api_key: str | None, authorization: str | None) -> str:
    """Idempotency scope = hash of the caller's credential (API key AND bearer token).

    The route wrapper runs before authentication, so the tenant is not known yet. Hashing the whole
    credential makes a cross-tenant replay impossible: two tenants never share a credential. (Hashing only
    ``X-API-Key`` gave every Bearer-JWT caller the same scope: Q-6.)"""
    return _h(f"{x_api_key or ''}\0{authorization or ''}", 12)


class MemoryIdempotencyStore:
    def __init__(self, ttl_s: float = 86400.0) -> None:
        self.ttl_s = ttl_s
        self._items: dict[tuple[str, str], tuple[str, float, Stored | None]] = {}
        self._lock = threading.Lock()

    def begin(self, scope: str, key: str, fingerprint: str) -> tuple[State, Stored | None]:
        now = time.time()
        with self._lock:
            cur = self._items.get((scope, key))
            if cur is not None and cur[1] <= now:
                cur = None
            if cur is None:
                self._items[(scope, key)] = (fingerprint, now + min(self.ttl_s, INFLIGHT_TTL_S), None)
                return "new", None
            fp, _, stored = cur
            if fp != fingerprint:
                return "mismatch", None
            return ("replay", stored) if stored else ("in_progress", None)

    def complete(self, scope: str, key: str, fingerprint: str, stored: Stored) -> None:
        with self._lock:
            self._items[(scope, key)] = (fingerprint, time.time() + self.ttl_s, stored)

    def release(self, scope: str, key: str) -> None:
        with self._lock:
            self._items.pop((scope, key), None)


class RedisIdempotencyStore:
    def __init__(self, client: Any, ttl_s: float = 86400.0) -> None:
        import redis

        self._errors: tuple[type[BaseException], ...] = (redis.RedisError, OSError)
        self.client = client
        self.ttl_s = ttl_s

    @staticmethod
    def _k(scope: str, key: str) -> str:
        return f"kairos:idem:v1:{scope}:{_h(key)}"

    def begin(self, scope: str, key: str, fingerprint: str) -> tuple[State, Stored | None]:
        k = self._k(scope, key)
        try:
            for _ in range(2):
                if self.client.set(k, json.dumps({"fp": fingerprint}), nx=True, ex=int(INFLIGHT_TTL_S)):
                    return "new", None
                raw = self.client.get(k)
                if raw is None:  # expired between SET and GET: try again
                    continue
                d = json.loads(raw)
                if d["fp"] != fingerprint:
                    return "mismatch", None
                if "status" in d:
                    return "replay", Stored(d["status"], base64.b64decode(d["body"]), d["ct"])
                return "in_progress", None
        except self._errors as e:
            log.warning("idempotency store down; running unprotected", fields={"error": str(e)})
        return "new", None

    def complete(self, scope: str, key: str, fingerprint: str, stored: Stored) -> None:
        try:
            val = {"fp": fingerprint, "status": stored.status, "ct": stored.content_type,
                   "body": base64.b64encode(stored.body).decode()}
            self.client.set(self._k(scope, key), json.dumps(val), ex=max(1, round(self.ttl_s)))
        except self._errors as e:
            log.warning("idempotency store write failed", fields={"error": str(e)})

    def release(self, scope: str, key: str) -> None:
        try:
            self.client.delete(self._k(scope, key))
        except self._errors as e:
            log.warning("idempotency store release failed", fields={"error": str(e)})


class PgIdempotencyStore:
    """Postgres store for production without Redis. Table comes from migration 0002."""

    def __init__(self, dsn: str, ttl_s: float = 86400.0, max_size: int = 4) -> None:
        from psycopg_pool import ConnectionPool

        self.ttl_s = ttl_s
        self._pool = ConnectionPool(dsn.replace("postgresql+psycopg://", "postgresql://", 1),
                                    min_size=1, max_size=max_size, open=True)

    def begin(self, scope: str, key: str, fingerprint: str) -> tuple[State, Stored | None]:
        k = _h(key)
        with self._pool.connection() as con, con.cursor() as cur:
            cur.execute("DELETE FROM idempotency_keys WHERE scope=%s AND key=%s AND expires_at < now()",
                        (scope, k))
            cur.execute(
                "INSERT INTO idempotency_keys(scope, key, fingerprint, expires_at) "
                "VALUES (%s,%s,%s, now() + make_interval(secs => %s)) ON CONFLICT DO NOTHING",
                (scope, k, fingerprint, min(self.ttl_s, INFLIGHT_TTL_S)))
            if cur.rowcount == 1:
                return "new", None
            cur.execute("SELECT fingerprint, status, body, content_type FROM idempotency_keys "
                        "WHERE scope=%s AND key=%s", (scope, k))
            row = cur.fetchone()
        if row is None:
            return "in_progress", None
        fp, status, body, ct = row
        if fp != fingerprint:
            return "mismatch", None
        if status is None:
            return "in_progress", None
        return "replay", Stored(status, bytes(body), ct)

    def complete(self, scope: str, key: str, fingerprint: str, stored: Stored) -> None:
        with self._pool.connection() as con, con.cursor() as cur:
            cur.execute(
                "UPDATE idempotency_keys SET status=%s, body=%s, content_type=%s, "
                "expires_at = now() + make_interval(secs => %s) WHERE scope=%s AND key=%s",
                (stored.status, stored.body, stored.content_type, self.ttl_s, scope, _h(key)))

    def release(self, scope: str, key: str) -> None:
        with self._pool.connection() as con, con.cursor() as cur:
            cur.execute("DELETE FROM idempotency_keys WHERE scope=%s AND key=%s", (scope, _h(key)))

    def close(self) -> None:
        self._pool.close()


def build_store(settings: Settings) -> IdempotencyStore:
    if settings.idempotency_backend == "redis":
        from kairos.infra.redis import make_redis

        assert settings.redis_url is not None
        return RedisIdempotencyStore(make_redis(settings.redis_url), settings.idempotency_ttl_s)
    if settings.idempotency_backend == "postgres":
        assert settings.pg_dsn is not None
        return PgIdempotencyStore(settings.pg_dsn, settings.idempotency_ttl_s)
    return MemoryIdempotencyStore(settings.idempotency_ttl_s)


class IdempotentRoute(APIRoute):
    """Route class: honours ``Idempotency-Key`` on POST routes. GET routes are untouched."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            key = request.headers.get("idempotency-key")
            store: IdempotencyStore | None = getattr(request.app.state, "idempotency", None)
            if request.method != "POST" or not key or store is None:
                return await original(request)
            scope = credential_scope(request.headers.get("x-api-key"), request.headers.get("authorization"))
            fp = fingerprint(request.method, request.url.path, await request.body())
            state, stored = await run_in_threadpool(store.begin, scope, key, fp)
            if state == "mismatch":
                return JSONResponse({"detail": "Idempotency-Key was already used with a different request"},
                                    status_code=422)
            if state == "in_progress":
                return JSONResponse({"detail": "request in progress"}, status_code=409)
            if state == "replay" and stored is not None:
                return Response(stored.body, status_code=stored.status, media_type=stored.content_type,
                                headers={"Idempotent-Replayed": "true"})
            try:
                response = await original(request)
            except BaseException:
                await run_in_threadpool(store.release, scope, key)
                raise
            if 200 <= response.status_code < 300 and not isinstance(response, StreamingResponse):
                await run_in_threadpool(store.complete, scope, key, fp, Stored(
                    response.status_code, bytes(response.body), response.media_type or "application/json"))
            else:
                await run_in_threadpool(store.release, scope, key)
            return response

        return handler
