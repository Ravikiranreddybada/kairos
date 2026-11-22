"""One contract for every Warehouse backend. DuckDB runs here; Postgres in tests/service."""

from __future__ import annotations

import threading
from typing import Any

import duckdb
import pandas as pd
import pytest

from kairos.data.protocol import WarehouseProtocol
from kairos.data.synthetic import generate
from kairos.data.warehouse import Warehouse

DS = generate(n_stores=2, n_skus=3, days=120, seed=3)


def _frames(run_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    dates = pd.date_range("2030-01-01", periods=5)
    rows = [(d, s, k, 1.0, 0.5, 1.5, "m", run_id) for d in dates for s in ("S01", "S02")
            for k in ("SKU001", "SKU002")]
    bottom = pd.DataFrame(rows, columns=["date", "store_id", "sku_id", "yhat", "lo", "hi", "model", "run_id"])
    coherent = pd.DataFrame([(d, "total", 4.0, run_id) for d in dates],
                            columns=["date", "node", "yhat", "run_id"])
    return bottom, coherent


class WarehouseContract:
    """Subclasses provide the `wh` fixture: an EMPTY warehouse ready for `load`."""

    @pytest.fixture()
    def loaded(self, wh: WarehouseProtocol) -> WarehouseProtocol:
        wh.load(DS)
        return wh

    def test_load_and_table(self, loaded: WarehouseProtocol) -> None:
        assert len(loaded.table("dim_store")) == len(DS.stores)
        assert len(loaded.table("fact_sales")) == len(DS.sales)

    def test_unknown_table_rejected(self, loaded: WarehouseProtocol) -> None:
        with pytest.raises(ValueError):
            loaded.table("pg_catalog.pg_user")

    def test_sales_filters_and_order(self, loaded: WarehouseProtocol) -> None:
        df = loaded.sales(store_id="S01", sku_id="SKU001")
        assert set(df.store_id) == {"S01"} and set(df.sku_id) == {"SKU001"}
        assert pd.api.types.is_datetime64_any_dtype(df["date"])
        assert df["date"].is_monotonic_increasing

    def test_query_with_params(self, loaded: WarehouseProtocol) -> None:
        df = loaded.query("SELECT COUNT(*) AS n FROM fact_sales WHERE store_id = ? AND sku_id = ?",
                          ["S01", "SKU001"])
        assert int(df["n"][0]) == len(loaded.sales("S01", "SKU001"))

    def test_publish_replaces_both_tables(self, loaded: WarehouseProtocol) -> None:
        loaded.publish_forecasts(*_frames("r1"))
        loaded.publish_forecasts(*_frames("r2"))
        fc = loaded.query("SELECT COUNT(*) AS n, COUNT(DISTINCT run_id) AS r, MIN(run_id) AS id "
                          "FROM fact_forecast")
        assert (int(fc["n"][0]), int(fc["r"][0]), fc["id"][0]) == (20, 1, "r2")
        h = loaded.query("SELECT COUNT(*) AS n, MIN(run_id) AS id FROM fact_forecast_hierarchy")
        assert (int(h["n"][0]), h["id"][0]) == (5, "r2")

    def test_readers_never_see_half_published_state(self, loaded: WarehouseProtocol) -> None:
        loaded.publish_forecasts(*_frames("r0"))
        stop = threading.Event()
        bad: list[Any] = []

        def reader() -> None:
            while not stop.is_set():
                try:
                    a = loaded.query("SELECT COUNT(*) AS n, COUNT(DISTINCT run_id) AS r FROM fact_forecast")
                    if (int(a["n"][0]), int(a["r"][0])) != (20, 1):
                        bad.append(("fact_forecast", a.to_dict("records")))
                except Exception as e:  # a reader error is a failure too
                    bad.append(repr(e))

        threads = [threading.Thread(target=reader) for _ in range(8)]
        for t in threads:
            t.start()
        try:
            for i in range(15):
                loaded.publish_forecasts(*_frames(f"w{i}"))
        finally:
            stop.set()
            for t in threads:
                t.join()
        assert not bad, bad[:3]


class TestDuckDBContract(WarehouseContract):
    @pytest.fixture()
    def wh(self) -> Warehouse:
        return Warehouse(":memory:")


def test_duckdb_keeps_external_access_off() -> None:
    wh = Warehouse(":memory:")
    with pytest.raises(duckdb.Error):
        wh.query("SELECT * FROM read_csv('/etc/hosts')")
