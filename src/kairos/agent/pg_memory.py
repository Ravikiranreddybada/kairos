"""Postgres conversation memory (ADR-0025). Same behaviour as ``Memory``; shared by all replicas."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from psycopg_pool import ConnectionPool

from kairos.agent.memory import Memory
from kairos.data.stores import PgSession


class PgMemory(Memory):
    _UPSERT_PREF = ("INSERT INTO prefs VALUES (?,?,?) "
                    "ON CONFLICT (session_id, key) DO UPDATE SET value = EXCLUDED.value")

    def __init__(self, dsn: str, max_turns: int = 6, max_size: int = 4) -> None:
        # Deliberately no super().__init__(): that opens the local file store.
        self.max_turns = max_turns
        self._pool = ConnectionPool(dsn.replace("postgresql+psycopg://", "postgresql://", 1),
                                    min_size=1, max_size=max_size, open=True)
        self._pool.wait(timeout=30)

    @contextmanager
    def _tx(self) -> Iterator[Any]:
        with self._pool.connection() as con:
            yield PgSession(con, dict_rows=False)

    @contextmanager
    def _read(self) -> Iterator[Any]:
        with self._pool.connection() as con:
            yield PgSession(con, dict_rows=False)

    def close(self) -> None:
        self._pool.close()
