"""Storage contract shared by analytical and production warehouses."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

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

    def load_frames(
        self,
        frames: dict[str, pd.DataFrame],
        run: dict[str, Any] | None = None,
        quarantine: pd.DataFrame | None = None,
        supersede: bool = False,
    ) -> None: ...

    def has_table(self, name: str) -> bool: ...

    def distinct(self, table: str, column: str) -> set[str]: ...

    def ingest_run_exists(self, table: str, file_hash: str) -> bool: ...

    def data_revision(self) -> str: ...

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None: ...

    def close(self) -> None: ...
