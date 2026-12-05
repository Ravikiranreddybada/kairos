"""PostgreSQL conversation memory for multi-replica deployments (one tenant per instance)."""

from __future__ import annotations

import time
from typing import Any, cast

from psycopg.rows import dict_row

from kairos.agent.memory import _SL
from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction
from kairos.tenancy import DEFAULT_TENANT


class PgMemory:
    def __init__(self, dsn: str, max_turns: int = 6, tenant_id: str = DEFAULT_TENANT) -> None:
        self.tenant_id = tenant_id
        self._pool = acquire_pool(dsn)
        self.max_turns = max_turns

    def _tx(self) -> Any:
        return tenant_transaction(self._pool, self.tenant_id, row_factory=dict_row)

    def history(self, session_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = cast(
                list[dict[str, Any]],
                conn.execute(
                    "SELECT question, answer FROM turns WHERE tenant_id=%s AND session_id=%s "
                    "ORDER BY ts DESC LIMIT %s",
                    [self.tenant_id, session_id, self.max_turns],
                ).fetchall(),
            )
        messages: list[dict[str, Any]] = []
        for row in reversed(rows):
            messages += [
                {"role": "user", "content": row["question"]},
                {"role": "assistant", "content": row["answer"]},
            ]
        return messages

    def append(self, session_id: str, question: str, answer: str) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO turns(session_id, ts, question, answer) VALUES (%s,%s,%s,%s)",
                [session_id, time.time(), question, answer],
            )

    def learn(self, session_id: str, question: str) -> dict[str, str]:
        learned: dict[str, str] = {}
        match = _SL.search(question)
        if match:
            learned["service_level"] = str(float(match.group(1)) / 100)
        with self._tx() as conn:
            for key, value in learned.items():
                conn.execute(
                    "INSERT INTO prefs(session_id, key, value) VALUES (%s,%s,%s) "
                    "ON CONFLICT(tenant_id, session_id, key) DO UPDATE SET value=EXCLUDED.value",
                    [session_id, key, value],
                )
        return learned

    def prefs(self, session_id: str) -> dict[str, str]:
        with self._tx() as conn:
            rows = cast(
                list[dict[str, str]],
                conn.execute(
                    "SELECT key, value FROM prefs WHERE tenant_id=%s AND session_id=%s",
                    [self.tenant_id, session_id],
                ).fetchall(),
            )
        return {row["key"]: row["value"] for row in rows}

    def clear(self) -> None:
        """Test helper: remove this tenant's rows only."""
        with self._tx() as conn:
            conn.execute("DELETE FROM turns WHERE tenant_id=%s", [self.tenant_id])
            conn.execute("DELETE FROM prefs WHERE tenant_id=%s", [self.tenant_id])

    def close(self) -> None:
        release_pool(self._pool)
