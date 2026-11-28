from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import pandas as pd
import pytest

from kairos.data.protocol import WarehouseProtocol
from kairos.data.synthetic import generate
from kairos.data.warehouse import Warehouse


def forecast_frames(run_id: str, value: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    bottom = pd.DataFrame(
        [[pd.Timestamp("2026-01-01"), "S01", "SKU001", value, value - 1, value + 1, "ets", run_id]],
        columns=["date", "store_id", "sku_id", "yhat", "lo", "hi", "model", "run_id"],
    )
    hierarchy = pd.DataFrame(
        [[pd.Timestamp("2026-01-01"), "total", value, run_id]],
        columns=["date", "node", "yhat", "run_id"],
    )
    return bottom, hierarchy


def assert_warehouse_contract(warehouse: WarehouseProtocol) -> None:
    dataset = generate(n_stores=1, n_skus=2, days=100, seed=3)
    warehouse.load(dataset)
    assert len(warehouse.sales()) == len(dataset.sales)
    assert set(warehouse.table("dim_store")["store_id"]) == set(dataset.stores["store_id"])
    assert len(warehouse.query("SELECT * FROM fact_inventory")) == len(dataset.inventory)
    with pytest.raises(ValueError, match="unknown table"):
        warehouse.table("not_a_table")
    warehouse.publish_forecasts(*forecast_frames("run-1", 10.0))
    warehouse.publish_forecasts(*forecast_frames("run-2", 20.0))
    assert warehouse.query("SELECT run_id FROM fact_forecast").iloc[0, 0] == "run-2"
    assert warehouse.query("SELECT run_id FROM fact_forecast_hierarchy").iloc[0, 0] == "run-2"


def test_duckdb_warehouse_contract() -> None:
    warehouse = Warehouse()
    assert isinstance(warehouse, WarehouseProtocol)
    try:
        assert_warehouse_contract(warehouse)
    finally:
        warehouse.close()


def test_duckdb_publish_is_atomic(monkeypatch: pytest.MonkeyPatch) -> None:
    warehouse = Warehouse()
    warehouse.publish_forecasts(*forecast_frames("run-1", 10.0))
    original_cursor = warehouse.cursor

    class FailingCursor:
        def __init__(self, cursor: Any) -> None:
            self.cursor = cursor

        def execute(self, statement: str, parameters: Any = None) -> Any:
            if "fact_forecast_hierarchy" in statement:
                raise RuntimeError("injected publish failure")
            return (
                self.cursor.execute(statement, parameters)
                if parameters is not None
                else self.cursor.execute(statement)
            )

        def __getattr__(self, name: str) -> Any:
            return getattr(self.cursor, name)

    @contextmanager
    def failing_cursor() -> Any:
        with original_cursor() as cursor:
            yield FailingCursor(cursor)

    monkeypatch.setattr(warehouse, "cursor", failing_cursor)
    with pytest.raises(RuntimeError, match="injected publish failure"):
        warehouse.publish_forecasts(*forecast_frames("run-2", 20.0))
    monkeypatch.undo()
    assert warehouse.query("SELECT DISTINCT run_id FROM fact_forecast").iloc[0, 0] == "run-1"
    warehouse.close()
