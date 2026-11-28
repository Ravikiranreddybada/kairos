"""Storage contract shared by analytical and production warehouses."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import pandas as pd

from kairos.data.synthetic import SyntheticDataset


@runtime_checkable
class WarehouseProtocol(Protocol):
    def query(
        self, sql: str, params: list[object] | None = None, timeout_s: float | None = None
    ) -> pd.DataFrame: ...

    def sales(self, store_id: str | None = None, sku_id: str | None = None) -> pd.DataFrame: ...

    def table(self, name: str) -> pd.DataFrame: ...

    def load(self, ds: SyntheticDataset) -> None: ...

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None: ...

    def close(self) -> None: ...
