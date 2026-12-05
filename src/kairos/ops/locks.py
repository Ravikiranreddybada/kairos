"""Leased locks for work which must not overlap between API replicas.

The local implementation keeps the development/offline runtime dependency-free.
Postgres uses a transaction-scoped advisory lock held on a pool connection;
Redis uses its usual token plus a compare-and-renew Lua script.  Both remote
forms lose ownership automatically if their process dies.
"""

from __future__ import annotations

import asyncio
import hashlib
import secrets
import threading
from abc import ABC, abstractmethod
from contextlib import ExitStack
from typing import Any


class TrainLock(ABC):
    """A non-blocking exclusive lease for a tenant's train/rollback work."""

    @abstractmethod
    async def acquire(self) -> bool: ...

    @abstractmethod
    async def release(self) -> None: ...


class InProcessTrainLock(TrainLock):
    def __init__(self) -> None:
        self._lock = asyncio.Lock()

    async def acquire(self) -> bool:
        if self._lock.locked():
            return False
        await self._lock.acquire()
        return True

    async def release(self) -> None:
        if self._lock.locked():
            self._lock.release()


class RedisTrainLock(TrainLock):
    """Redis lease with ownership-checked renewal and release."""

    _RENEW = (
        "if redis.call('get', KEYS[1]) == ARGV[1] then "
        "return redis.call('pexpire', KEYS[1], ARGV[2]) else return 0 end"
    )
    _RELEASE = (
        "if redis.call('get', KEYS[1]) == ARGV[1] then "
        "return redis.call('del', KEYS[1]) else return 0 end"
    )

    def __init__(self, client: Any, key: str, ttl_s: float, heartbeat_s: float) -> None:
        self._client, self._key = client, key
        self._ttl_ms = max(1, int(ttl_s * 1000))
        self._heartbeat_s = heartbeat_s
        self._token: str | None = None
        self._beat: asyncio.Task[None] | None = None

    async def acquire(self) -> bool:
        token = secrets.token_urlsafe(24)
        acquired = await asyncio.to_thread(
            self._client.set, self._key, token, nx=True, px=self._ttl_ms
        )
        if not acquired:
            return False
        self._token = token
        self._beat = asyncio.create_task(self._heartbeat())
        return True

    async def _heartbeat(self) -> None:
        while self._token is not None:
            await asyncio.sleep(self._heartbeat_s)
            token = self._token
            if token is None:
                return
            renewed = await asyncio.to_thread(
                self._client.eval, self._RENEW, 1, self._key, token, self._ttl_ms
            )
            if not renewed:
                self._token = None
                return

    async def release(self) -> None:
        token, self._token = self._token, None
        if self._beat is not None:
            self._beat.cancel()
            self._beat = None
        if token is not None:
            await asyncio.to_thread(self._client.eval, self._RELEASE, 1, self._key, token)


class PostgresTrainLock(TrainLock):
    """Postgres advisory transaction lock; socket death rolls it back automatically."""

    def __init__(self, dsn: str, tenant_id: str, name: str = "train") -> None:
        self._dsn, self._tenant_id = dsn, tenant_id
        self._key = int.from_bytes(
            hashlib.blake2b(f"kairos:{name}:{tenant_id}".encode(), digest_size=8).digest(),
            "big",
            signed=True,
        )
        self._stack: ExitStack | None = None
        self._pool: Any | None = None
        self._guard = threading.Lock()

    async def acquire(self) -> bool:
        return await asyncio.to_thread(self._acquire)

    def _acquire(self) -> bool:
        with self._guard:
            if self._stack is not None:
                return False
            from kairos.infra.pg import acquire_pool, tenant_transaction

            pool = acquire_pool(self._dsn)
            stack = ExitStack()
            try:
                conn = stack.enter_context(tenant_transaction(pool, self._tenant_id))
                row = conn.execute("SELECT pg_try_advisory_xact_lock(%s)", [self._key]).fetchone()
                if not row or not row[0]:
                    stack.close()
                    from kairos.infra.pg import release_pool

                    release_pool(pool)
                    return False
            except BaseException:
                stack.close()
                from kairos.infra.pg import release_pool

                release_pool(pool)
                raise
            self._stack = stack
            self._pool = pool
            return True

    async def release(self) -> None:
        await asyncio.to_thread(self._release)

    def _release(self) -> None:
        with self._guard:
            stack, pool = self._stack, self._pool
            self._stack, self._pool = None, None
            if stack is not None:
                stack.close()
            if pool is not None:
                from kairos.infra.pg import release_pool

                release_pool(pool)


def build_train_lock(settings: Any, tenant_id: str) -> TrainLock:
    """Select the configured optional backend; no backend is contacted until acquired."""
    backend = settings.training_lock_backend
    if backend == "postgres":
        if not settings.pg_dsn:
            raise ValueError("KAIROS_PG_DSN is required for KAIROS_TRAINING_LOCK_BACKEND=postgres")
        return PostgresTrainLock(settings.pg_dsn, tenant_id)
    if backend == "redis":
        from kairos.infra.redis import redis_client

        return RedisTrainLock(
            redis_client(settings.redis_url),
            f"kairos:lock:train:{tenant_id}",
            settings.training_lock_ttl_s,
            settings.training_lock_heartbeat_s,
        )
    return InProcessTrainLock()
