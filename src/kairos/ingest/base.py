"""Connector Protocol and result types. ERP/WMS adapters plug in by implementing ``Connector``."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Literal, Protocol

Status = Literal["loaded", "rejected", "skipped_duplicate"]


class IngestError(RuntimeError):
    """A clear, user-facing ingestion failure (bad path, missing bucket, unreadable file)."""


@dataclass(frozen=True)
class RawFile:
    """One file as bytes. ``name`` is the path or object key; the extension picks the parser."""

    name: str
    data: bytes


class Connector(Protocol):
    """Read-only source of raw files. A connector never writes to the warehouse (the pipeline does)."""

    name: str

    def fetch(self, source: str) -> Iterator[RawFile]: ...


@dataclass
class IngestResult:
    run_id: str
    connector: str
    source: str
    file: str
    table: str
    file_hash: str
    status: Status
    rows_read: int = 0
    rows_loaded: int = 0
    rows_quarantined: int = 0
    reasons: dict[str, int] = field(default_factory=dict)
    error: str | None = None
    quality: dict[str, object] | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
