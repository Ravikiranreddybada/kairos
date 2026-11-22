"""Seams for shared state (ADR-0025): ledger, memory and artifact stores.

Defaults stay local (SQLite file, in-memory, local disk). Shared implementations
(Postgres, S3-compatible) are opt-in through ``Settings``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Protocol


class LedgerStore(Protocol):
    def propose(self, snapshot: dict[str, Any], actor: str) -> dict[str, Any]: ...

    def decide(self, proposal_id: str, approve: bool, actor: str, qty: float | None = None,
               reason: str | None = None) -> dict[str, Any]: ...

    def record_outcome(self, proposal_id: str, actual_demand: float, actor: str) -> dict[str, Any]: ...

    def get(self, proposal_id: str) -> dict[str, Any]: ...

    def find(self, store_id: str | None = None, sku_id: str | None = None, status: str | None = None,
             limit: int = 20) -> list[dict[str, Any]]: ...

    def lessons(self, store_id: str | None = None, sku_id: str | None = None) -> list[dict[str, Any]]: ...

    def audit_log(self, proposal_id: str) -> list[dict[str, Any]]: ...

    def verify_chain(self) -> dict[str, Any]: ...

    def close(self) -> None: ...


class MemoryStore(Protocol):
    max_turns: int

    def history(self, session_id: str) -> list[dict[str, Any]]: ...

    def append(self, session_id: str, question: str, answer: str) -> None: ...

    def learn(self, session_id: str, question: str) -> dict[str, str]: ...

    def prefs(self, session_id: str) -> dict[str, str]: ...


class ArtifactStore(Protocol):
    """Flat key -> bytes store. Keys use ``/`` separators (``runs/<id>/manifest.json``)."""

    def put(self, key: str, data: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def list_prefix(self, prefix: str) -> list[str]: ...


class LocalArtifactStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError(f"key escapes the store: {key}")
        return p

    def put(self, key: str, data: bytes) -> None:
        p = self._p(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)

    def get(self, key: str) -> bytes:
        return self._p(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._p(key).is_file()

    def list_prefix(self, prefix: str) -> list[str]:
        base = self.root.resolve()
        return sorted(str(p.relative_to(base)) for p in base.rglob("*")
                      if p.is_file() and str(p.relative_to(base)).startswith(prefix))


_QMARK = re.compile(r"'[^']*'|\?|%")


def qmark_to_pg(sql: str) -> str:
    """`?` placeholders -> psycopg `%s` (quoted text untouched, literal `%` escaped)."""
    return _QMARK.sub(lambda m: "%s" if m.group() == "?" else "%%" if m.group() == "%"
                      else m.group().replace("%", "%%"), sql)


class PgSession:
    """A tiny `execute(sql, params)` facade over a psycopg connection.

    Lets the local ledger and memory SQL (written with `?`) run unchanged on Postgres.
    """

    def __init__(self, con: Any, dict_rows: bool) -> None:
        self._con = con
        self._dict_rows = dict_rows

    def execute(self, sql: str, params: Any = ()) -> Any:
        from psycopg.rows import dict_row, tuple_row

        cur = self._con.cursor(row_factory=dict_row if self._dict_rows else tuple_row)
        cur.execute(qmark_to_pg(sql), list(params))
        return cur
