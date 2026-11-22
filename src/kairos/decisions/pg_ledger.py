"""Postgres decision ledger (ADR-0025). Same behaviour as ``DecisionLedger``.

Every write runs in one transaction that first takes a Postgres advisory lock. Two replicas
can therefore never read the same ``prev_hash`` (no forked chain) and never decide the same
proposal twice. Reads need no lock. The schema comes from Alembic (migration 0001).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from psycopg_pool import ConnectionPool

from kairos.data.stores import PgSession
from kairos.decisions.ledger import DecisionLedger

LEDGER_LOCK_ID = 7_301_001  # arbitrary, fixed: one lock for the whole ledger


class PgDecisionLedger(DecisionLedger):
    def __init__(self, dsn: str, max_size: int = 4) -> None:
        # Deliberately no super().__init__(): that opens the local file store.
        self._pool = ConnectionPool(dsn.replace("postgresql+psycopg://", "postgresql://", 1),
                                    min_size=1, max_size=max_size, open=True)
        self._pool.wait(timeout=30)

    @contextmanager
    def _tx(self) -> Iterator[Any]:
        with self._pool.connection() as con:  # commits on success, rolls back on error
            con.execute("SELECT pg_advisory_xact_lock(%s)", (LEDGER_LOCK_ID,))
            yield PgSession(con, dict_rows=True)

    @contextmanager
    def _read(self) -> Iterator[Any]:
        with self._pool.connection() as con:
            yield PgSession(con, dict_rows=True)

    def close(self) -> None:
        self._pool.close()
