"""PostgreSQL conversation memory for multi-replica deployments."""

from __future__ import annotations

import time
from typing import Any, cast

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from kairos.agent.memory import _SL


class PgMemory:
    def __init__(self, dsn: str, max_turns: int = 6) -> None:
        dsn = dsn.replace("postgresql+psycopg://", "postgresql://", 1)
        self._pool = ConnectionPool(dsn, min_size=1, max_size=8, kwargs={"row_factory": dict_row})
        self.max_turns = max_turns

    def history(self, session_id: str) -> list[dict[str, Any]]:
        with self._pool.connection() as conn:
            rows = cast(
                list[dict[str, Any]],
                conn.execute(
                    "SELECT question, answer FROM turns WHERE session_id=%s ORDER BY ts DESC LIMIT %s",
                    [session_id, self.max_turns],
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
        with self._pool.connection() as conn:
            conn.execute(
                "INSERT INTO turns(session_id, ts, question, answer) VALUES (%s,%s,%s,%s)",
                [session_id, time.time(), question, answer],
            )

    def learn(self, session_id: str, question: str) -> dict[str, str]:
        learned: dict[str, str] = {}
        match = _SL.search(question)
        if match:
            learned["service_level"] = str(float(match.group(1)) / 100)
        with self._pool.connection() as conn:
            for key, value in learned.items():
                conn.execute(
                    "INSERT INTO prefs(session_id, key, value) VALUES (%s,%s,%s) "
                    "ON CONFLICT(session_id, key) DO UPDATE SET value=EXCLUDED.value",
                    [session_id, key, value],
                )
        return learned

    def prefs(self, session_id: str) -> dict[str, str]:
        with self._pool.connection() as conn:
            rows = cast(
                list[dict[str, str]],
                conn.execute(
                    "SELECT key, value FROM prefs WHERE session_id=%s", [session_id]
                ).fetchall(),
            )
        return {row["key"]: row["value"] for row in rows}

    def clear(self) -> None:
        with self._pool.connection() as conn:
            conn.execute("TRUNCATE turns, prefs")

    def close(self) -> None:
        self._pool.close()
