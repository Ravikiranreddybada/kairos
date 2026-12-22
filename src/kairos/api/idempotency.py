"""``Idempotency-Key`` for mutating routes (a retried request runs once).

Rules, per tenant and principal:

* same key, same request  -> the first successful response is replayed
* same key, other request -> 422
* same key while running  -> 409
* the operation refused (4xx, ledger conflict) -> key released, nothing stored
* the operation crashed unexpectedly -> key stays reserved for the lock time,
  because it may already have changed something

Stores: memory (one replica), Redis, or Postgres.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from kairos.api.executors import Saturated
from kairos.config import Settings
from kairos.decisions.ledger import LedgerError
from kairos.forecasting.service import NotFound, NotReady
from kairos.observability import get_logger
from kairos.tenancy import RequestContext

log = get_logger(__name__)

# Raised before anything was changed, so a retry may safely run again.
NO_EFFECT_ERRORS: tuple[type[Exception], ...] = (HTTPException, LedgerError, NotFound, NotReady, Saturated)
REPLAY_HEADER = "Idempotency-Replayed"
_MEMORY_MAX_ITEMS = 10_000


@dataclass
class Record:
    fingerprint: str
    token: str
    status_code: int | None = None  # None while the first request is still running
    body: str | None = None


@runtime_checkable
class IdempotencyStore(Protocol):
    def reserve(
        self, tenant: str, key: str, fingerprint: str, token: str, ttl_s: int
    ) -> Record | None:
        """Atomically claim ``key``. ``None`` = claimed by the caller; else the existing record."""
        ...

    def complete(
        self, tenant: str, key: str, token: str, status_code: int, body: str, ttl_s: int
    ) -> None: ...

    def release(self, tenant: str, key: str, token: str) -> None: ...


class MemoryIdempotencyStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._items: dict[tuple[str, str], tuple[Record, float]] = {}
        self._lock = threading.Lock()

    def reserve(
        self, tenant: str, key: str, fingerprint: str, token: str, ttl_s: int
    ) -> Record | None:
        now = self._clock()
        with self._lock:
            if len(self._items) >= _MEMORY_MAX_ITEMS:
                self._items = {k: v for k, v in self._items.items() if v[1] > now}
                while len(self._items) >= _MEMORY_MAX_ITEMS:
                    self._items.pop(next(iter(self._items)))
            found = self._items.get((tenant, key))
            if found and found[1] > now:
                return found[0]
            self._items[(tenant, key)] = (Record(fingerprint, token), now + ttl_s)
            return None

    def complete(
        self, tenant: str, key: str, token: str, status_code: int, body: str, ttl_s: int
    ) -> None:
        with self._lock:
            found = self._items.get((tenant, key))
            if found and found[0].token == token:
                record = Record(found[0].fingerprint, token, status_code, body)
                self._items[(tenant, key)] = (record, self._clock() + ttl_s)

    def release(self, tenant: str, key: str, token: str) -> None:
        with self._lock:
            found = self._items.get((tenant, key))
            if found and found[0].token == token:
                del self._items[(tenant, key)]


_COMPLETE = """
local raw = redis.call('GET', KEYS[1])
if not raw or cjson.decode(raw)['token'] ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
return 1
"""
_RELEASE = """
local raw = redis.call('GET', KEYS[1])
if not raw or cjson.decode(raw)['token'] ~= ARGV[1] then return 0 end
return redis.call('DEL', KEYS[1])
"""


class RedisIdempotencyStore:
    def __init__(self, client: Any) -> None:
        self.client = client
        self._complete = client.register_script(_COMPLETE)
        self._release = client.register_script(_RELEASE)

    @staticmethod
    def _key(tenant: str, key: str) -> str:
        from kairos.infra.keys import redis_key
        return redis_key(tenant, "idempotency", key)

    def reserve(
        self, tenant: str, key: str, fingerprint: str, token: str, ttl_s: int
    ) -> Record | None:
        name = self._key(tenant, key)
        value = json.dumps({"fingerprint": fingerprint, "token": token})
        for _ in range(3):  # the holder can expire between SET NX and GET
            if self.client.set(name, value, nx=True, ex=ttl_s):
                return None
            raw = self.client.get(name)
            if raw is not None:
                return Record(**json.loads(raw))
        raise RuntimeError("could not reserve the idempotency key")

    def complete(
        self, tenant: str, key: str, token: str, status_code: int, body: str, ttl_s: int
    ) -> None:
        name = self._key(tenant, key)
        raw = self.client.get(name)
        if raw is None:
            return
        value = {**json.loads(raw), "status_code": status_code, "body": body}
        self._complete(keys=[name], args=[token, json.dumps(value), ttl_s])

    def release(self, tenant: str, key: str, token: str) -> None:
        self._release(keys=[self._key(tenant, key)], args=[token])


class PgIdempotencyStore:
    def __init__(self, dsn: str) -> None:
        from kairos.infra.pg import acquire_pool

        self._pool = acquire_pool(dsn)

    def reserve(
        self, tenant: str, key: str, fingerprint: str, token: str, ttl_s: int
    ) -> Record | None:
        from kairos.infra.pg import tenant_transaction

        now = time.time()
        with tenant_transaction(self._pool, tenant) as conn:
            claimed = conn.execute(
                "INSERT INTO idempotency_keys(tenant_id, key_hash, fingerprint, token, expires_at) "
                "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, key_hash) DO UPDATE SET "
                "fingerprint=EXCLUDED.fingerprint, token=EXCLUDED.token, status_code=NULL, "
                "body=NULL, expires_at=EXCLUDED.expires_at "
                "WHERE idempotency_keys.expires_at <= %s RETURNING token",
                [tenant, key, fingerprint, token, now + ttl_s, now],
            ).fetchone()
            if claimed:
                return None
            row = conn.execute(
                "SELECT fingerprint, token, status_code, body FROM idempotency_keys "
                "WHERE tenant_id=%s AND key_hash=%s",
                [tenant, key],
            ).fetchone()
        if row is None:
            raise RuntimeError("could not reserve the idempotency key")
        return Record(*row)

    def complete(
        self, tenant: str, key: str, token: str, status_code: int, body: str, ttl_s: int
    ) -> None:
        from kairos.infra.pg import tenant_transaction

        now = time.time()
        with tenant_transaction(self._pool, tenant) as conn:
            conn.execute(
                "UPDATE idempotency_keys SET status_code=%s, body=%s, expires_at=%s "
                "WHERE tenant_id=%s AND key_hash=%s AND token=%s",
                [status_code, body, now + ttl_s, tenant, key, token],
            )
            conn.execute(
                "DELETE FROM idempotency_keys WHERE tenant_id=%s AND expires_at <= %s", [tenant, now]
            )

    def release(self, tenant: str, key: str, token: str) -> None:
        from kairos.infra.pg import tenant_transaction

        with tenant_transaction(self._pool, tenant) as conn:
            conn.execute(
                "DELETE FROM idempotency_keys WHERE tenant_id=%s AND key_hash=%s AND token=%s",
                [tenant, key, token],
            )


def backend_name(settings: Any) -> str:
    """Resolve ``auto``: Redis when the deployment already uses it, else Postgres, else memory."""
    chosen = getattr(settings, "idempotency_backend", "auto")
    if chosen != "auto":
        return str(chosen)
    shared = (getattr(settings, "limiter_backend", ""), getattr(settings, "cache_backend", ""))
    if "redis" in shared:
        return "redis"
    return "postgres" if getattr(settings, "pg_dsn", None) else "memory"


def build_store(settings: Settings) -> IdempotencyStore:
    name = backend_name(settings)
    if name == "redis":
        from kairos.infra.redis import redis_client

        return RedisIdempotencyStore(redis_client(settings.redis_url))
    if name == "postgres":
        if not settings.pg_dsn:
            raise ValueError("KAIROS_PG_DSN is required for the postgres idempotency store")
        return PgIdempotencyStore(settings.pg_dsn)
    return MemoryIdempotencyStore()


def fingerprint(method: str, target: str, body: bytes) -> str:
    return hashlib.sha256(f"{method}\n{target}\n".encode() + body).hexdigest()


class IdempotentCall:
    """One request's view of the store. Without a key it simply runs the operation."""

    def __init__(
        self,
        context: RequestContext,
        key: str | None,
        request_fingerprint: str,
        store: Callable[[], IdempotencyStore],
        ttl_s: int,
        lock_s: int,
    ) -> None:
        self.tenant = context.tenant_id
        self.key = (
            None
            if key is None
            else hashlib.sha256(f"{context.principal_id}\0{key}".encode()).hexdigest()
        )
        self.fingerprint = request_fingerprint
        self.token = uuid.uuid4().hex
        self._store = store
        self.ttl_s = ttl_s
        self.lock_s = lock_s

    def _begin(self) -> Response | None:
        """The stored response to replay, or ``None`` when this request must run."""
        assert self.key is not None
        try:
            found = self._store().reserve(
                self.tenant, self.key, self.fingerprint, self.token, self.lock_s
            )
        except Exception as exc:
            log.exception("idempotency store unavailable")
            raise HTTPException(503, "idempotency store unavailable; retry later") from exc
        if found is None:
            return None
        if found.fingerprint != self.fingerprint:
            raise HTTPException(422, "Idempotency-Key was already used with a different request")
        if found.status_code is None or found.body is None:
            raise HTTPException(409, "request in progress")
        return Response(
            found.body,
            status_code=found.status_code,
            media_type="application/json",
            headers={REPLAY_HEADER: "true"},
        )

    def _finish(self, result: Any, status_code: int) -> Response:
        assert self.key is not None
        body = json.dumps(jsonable_encoder(result))
        try:
            self._store().complete(self.tenant, self.key, self.token, status_code, body, self.ttl_s)
        except Exception:
            # The operation already happened: return its result, never hide it behind an error.
            log.exception("could not store the idempotent response")
        return Response(body, status_code=status_code, media_type="application/json")

    def _abandon(self) -> None:
        assert self.key is not None
        try:
            self._store().release(self.tenant, self.key, self.token)
        except Exception:
            log.exception("could not release the idempotency key")

    def execute(self, operation: Callable[[], Any], status_code: int = 200) -> Any:
        if self.key is None:
            return operation()
        replay = self._begin()
        if replay is not None:
            return replay
        try:
            result = operation()
        except NO_EFFECT_ERRORS:
            self._abandon()
            raise
        return self._finish(result, status_code)

    async def execute_async(
        self, operation: Callable[[], Awaitable[Any]], status_code: int = 200
    ) -> Any:
        if self.key is None:
            return await operation()
        replay = await run_in_threadpool(self._begin)
        if replay is not None:
            return replay
        try:
            result = await operation()
        except NO_EFFECT_ERRORS:
            await run_in_threadpool(self._abandon)
            raise
        return await run_in_threadpool(self._finish, result, status_code)
