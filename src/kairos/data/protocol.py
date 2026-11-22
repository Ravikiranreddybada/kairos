"""The Warehouse seam (ADR-0003, ADR-0024)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

import pandas as pd

from kairos.data.synthetic import SyntheticDataset

FORECAST_COLS = ["date", "store_id", "sku_id", "yhat", "lo", "hi", "model", "run_id"]
HIERARCHY_COLS = ["date", "node", "yhat", "run_id"]

# Tables the ingestion path may write (P0-16). Facts are upserted by key; the two log tables are append-only.
INGEST_UPSERT_KEYS: dict[str, list[str]] = {
    "fact_sales": ["date", "store_id", "sku_id"],
    "fact_inventory": ["store_id", "sku_id", "as_of"],
}
INGEST_APPEND_TABLES = ("quarantine", "ingest_runs")
INGEST_WRITABLE = (*INGEST_UPSERT_KEYS, *INGEST_APPEND_TABLES)
QUARANTINE_COLS = ["run_id", "table_name", "source_row", "reason", "raw", "created_at"]
INGEST_RUN_COLS = ["run_id", "connector", "source", "table_name", "file_name", "file_hash", "status",
                   "rows_read", "rows_loaded", "rows_quarantined", "reasons", "error", "started_at",
                   "finished_at"]


def check_ingest_tables(names: Iterable[str]) -> None:
    bad = sorted(set(names) - set(INGEST_WRITABLE))
    if bad:
        raise ValueError(f"table(s) not writable by ingestion: {bad}; allowed: {list(INGEST_WRITABLE)}")


class WarehouseProtocol(Protocol):
    def query(self, sql: str, params: list[object] | None = None,
              timeout_s: float | None = None) -> pd.DataFrame: ...

    def sales(self, store_id: str | None = None, sku_id: str | None = None) -> pd.DataFrame: ...

    def table(self, name: str) -> pd.DataFrame: ...

    def load(self, ds: SyntheticDataset) -> None: ...

    def load_frames(self, frames: dict[str, pd.DataFrame]) -> None:
        """Atomically upsert ``fact_sales``/``fact_inventory`` by key and append ``quarantine``/``ingest_runs``.

        Any other table name raises ValueError. Only the ingestion pipeline calls this.
        """
        ...

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None:
        """Atomically replace both served forecast tables. Called only by pipeline._publish."""
        ...

    def close(self) -> None: ...
