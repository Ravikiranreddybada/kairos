"""Shared Postgres pools and tenant-bound transactions.

Row-level security reads ``current_setting('kairos.tenant_id')``. It is set
transaction-locally here, so a pooled connection can never carry one tenant's
setting into another tenant's work. Imported only by Postgres backends.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from psycopg import Connection
from psycopg.rows import tuple_row
from psycopg_pool import ConnectionPool

from kairos.tenancy import DEFAULT_TENANT

POOL_MAX_SIZE = 24
_pools: dict[str, tuple[ConnectionPool, int]] = {}
_lock = threading.Lock()
_publication: ContextVar[tuple[ConnectionPool, str, Connection[Any]] | None] = ContextVar(
    "forecast_publication", default=None,
)


def normalize_dsn(value: str) -> str:
    return value.replace("postgresql+psycopg://", "postgresql://", 1)


def acquire_pool(dsn: str) -> ConnectionPool:
    """One pool per DSN, reference counted, so N tenants do not mean N pools."""
    key = normalize_dsn(dsn)
    with _lock:
        pool, users = _pools.get(key, (None, 0))
        if pool is None:
            pool = ConnectionPool(key, min_size=1, max_size=POOL_MAX_SIZE, open=True)
        _pools[key] = (pool, users + 1)
        return pool


def release_pool(pool: ConnectionPool) -> None:
    with _lock:
        for key, (candidate, users) in list(_pools.items()):
            if candidate is not pool:
                continue
            if users > 1:
                _pools[key] = (candidate, users - 1)
                return
            del _pools[key]
            candidate.close()
            return


@contextmanager
def tenant_transaction(
    pool: ConnectionPool,
    tenant_id: str,
    *,
    row_factory: Any = tuple_row,
    isolation: str | None = None,
    share_connection: bool = False,
) -> Iterator[Connection[Any]]:
    """A transaction whose rows are limited to ``tenant_id`` by row-level security."""
    publication = _publication.get()
    if publication is not None and publication[:2] == (pool, tenant_id):
        conn = publication[2]
        previous = conn.row_factory
        conn.row_factory = row_factory
        try:
            yield conn
        finally:
            conn.row_factory = previous
        return
    with pool.connection() as conn:
        conn.row_factory = row_factory  # set every time: pooled connections keep the last one
        with conn.transaction():
            if isolation == "read committed":
                conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("SELECT set_config('kairos.tenant_id', %s, true)", [tenant_id])
            if share_connection:
                token = _publication.set((pool, tenant_id, conn))
                try:
                    yield conn
                finally:
                    _publication.reset(token)
            else:
                yield conn


def bypasses_rls(pool: ConnectionPool) -> bool:
    with pool.connection() as conn:
        conn.row_factory = tuple_row
        row = conn.execute(
            "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
    return bool(row and row[0])


def require_rls(dsn: str, tenant_id: str, env: str) -> None:
    """Refuse a role that ignores row-level security wherever isolation matters.

    A superuser or BYPASSRLS role sees every tenant's rows whatever the policies
    say. That is tolerated only for the single default tenant outside prod.
    """
    if env != "prod" and tenant_id == DEFAULT_TENANT:
        return
    pool = acquire_pool(dsn)
    try:
        if bypasses_rls(pool):
            raise RuntimeError(
                "the Postgres role bypasses row-level security (superuser or BYPASSRLS); "
                "connect with a role that has neither (docs/07-runbooks/tenancy.md)"
            )
    finally:
        release_pool(pool)


def register_tenant(dsn: str, tenant_id: str) -> None:
    """Record a tenant so maintenance jobs (ledger verification) can find it."""
    pool = acquire_pool(dsn)
    try:
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO tenants(id, name, created_at) VALUES (%s, %s, %s) "
                "ON CONFLICT (id) DO NOTHING",
                [tenant_id, tenant_id, time.time()],
            )
    finally:
        release_pool(pool)


def list_tenants(dsn: str) -> list[str]:
    pool = acquire_pool(dsn)
    try:
        with pool.connection() as conn:
            conn.row_factory = tuple_row
            rows = conn.execute("SELECT id FROM tenants ORDER BY id").fetchall()
    finally:
        release_pool(pool)
    return sorted({DEFAULT_TENANT, *(str(row[0]) for row in rows)})
