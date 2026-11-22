"""Local CSV connector: a file, or a directory of ``*.csv`` read in name order."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from kairos.ingest.base import IngestError, RawFile


class CsvConnector:
    name = "csv"

    def fetch(self, source: str) -> Iterator[RawFile]:
        path = Path(source).expanduser()
        if not path.exists():
            raise IngestError(f"path not found: {source}")
        files = sorted(path.glob("*.csv")) if path.is_dir() else [path]
        for f in files:
            yield RawFile(f.name, f.read_bytes())
