"""Connector contract: how external data is offered to the ingestion pipeline.

A connector only *lists and reads*. It never writes: validation, quarantine and
loading belong to ``ingest.pipeline``, so every source gets the same checks.
ERP or WMS adapters implement the same two methods.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Protocol, runtime_checkable

from kairos.data.contracts import TABLE_CONTRACTS

SUFFIXES = (".csv", ".parquet")
TABLE_ALIASES = {
    **{name: name for name in TABLE_CONTRACTS},
    "suppliers": "dim_supplier",
    "stores": "dim_store",
    "skus": "dim_sku",
    "sales": "fact_sales",
    "inventory": "fact_inventory",
    "receipts": "fact_receipts",
}


class IngestError(ValueError):
    """The ingest request cannot run (unknown table, unreadable source, file too large)."""


@dataclass(frozen=True)
class SourceRef:
    name: str  # path or object URI, recorded with the run
    size: int


@runtime_checkable
class Connector(Protocol):
    name: str

    def list_files(self) -> Sequence[SourceRef]: ...

    def read(self, ref: SourceRef) -> bytes: ...


@dataclass
class IngestResult:
    source: str
    table: str
    status: str  # succeeded | skipped | rejected
    run_id: str | None = None
    rows_read: int = 0
    rows_loaded: int = 0
    rows_quarantined: int = 0
    reasons: dict[str, int] = field(default_factory=dict)
    detail: str = ""


def table_for(name: str, override: str | None = None) -> str:
    """Canonical table for a file: ``--table``, else its name, else its folder's name.

    ``sales.csv``, ``fact_sales_2026-01.csv`` and ``sales/part-000.parquet`` all
    mean ``fact_sales``.
    """
    if override:
        if override not in TABLE_ALIASES:
            raise IngestError(f"unknown table {override!r}; use one of {sorted(TABLE_ALIASES)}")
        return TABLE_ALIASES[override]
    path = PurePosixPath(name)
    for candidate in (path.stem, path.parent.name):
        lowered = candidate.lower()
        for alias in sorted(TABLE_ALIASES, key=len, reverse=True):
            if lowered == alias or lowered.startswith((f"{alias}_", f"{alias}-", f"{alias}.")):
                return TABLE_ALIASES[alias]
    raise IngestError(f"cannot tell which table {name!r} holds; name it after the table or pass --table")
