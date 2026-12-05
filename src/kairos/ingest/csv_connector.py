"""Local files: one CSV or Parquet file, or every one under a directory."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from kairos.ingest.base import SUFFIXES, IngestError, SourceRef


class CsvConnector:
    name = "csv"

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def list_files(self) -> Sequence[SourceRef]:
        if self.path.is_file():
            files = [self.path]
        elif self.path.is_dir():
            files = sorted(
                p for p in self.path.rglob("*") if p.is_file() and p.suffix.lower() in SUFFIXES
            )
        else:
            raise IngestError(f"no such file or directory: {self.path}")
        if not files:
            raise IngestError(f"no {' or '.join(SUFFIXES)} files under {self.path}")
        return [SourceRef(str(p), p.stat().st_size) for p in files]

    def read(self, ref: SourceRef) -> bytes:
        return Path(ref.name).read_bytes()
