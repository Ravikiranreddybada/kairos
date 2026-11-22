"""The Warehouse seam (ADR-0003, ADR-0024)."""

from __future__ import annotations

from typing import Protocol

import pandas as pd

from kairos.data.synthetic import SyntheticDataset

FORECAST_COLS = ["date", "store_id", "sku_id", "yhat", "lo", "hi", "model", "run_id"]
HIERARCHY_COLS = ["date", "node", "yhat", "run_id"]


class WarehouseProtocol(Protocol):
    def query(self, sql: str, params: list[object] | None = None,
              timeout_s: float | None = None) -> pd.DataFrame: ...

    def sales(self, store_id: str | None = None, sku_id: str | None = None) -> pd.DataFrame: ...

    def table(self, name: str) -> pd.DataFrame: ...

    def load(self, ds: SyntheticDataset) -> None: ...

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None:
        """Atomically replace both served forecast tables. Called only by pipeline._publish."""
        ...

    def close(self) -> None: ...
