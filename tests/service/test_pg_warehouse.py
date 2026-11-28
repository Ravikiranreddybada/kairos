from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pandas as pd
import pytest
from alembic import command
from alembic.config import Config

from kairos.data.pg_warehouse import PgWarehouse
from kairos.data.synthetic import generate

pytestmark = pytest.mark.service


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


def assert_warehouse_contract(warehouse: PgWarehouse) -> None:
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


@pytest.fixture
def pg_warehouse(pg_dsn: str) -> PgWarehouse:
    command.upgrade(Config("alembic.ini"), "head")
    warehouse = PgWarehouse(pg_dsn)
    yield warehouse
    warehouse.close()
    command.downgrade(Config("alembic.ini"), "base")


def test_postgres_warehouse_contract(pg_warehouse: PgWarehouse) -> None:
    assert_warehouse_contract(pg_warehouse)


def test_readers_never_observe_partial_publish(pg_warehouse: PgWarehouse) -> None:
    pg_warehouse.publish_forecasts(*forecast_frames("run-1", 10.0))
    start = Event()

    def read_until_done() -> list[tuple[int, int]]:
        start.wait()
        return [
            (
                len(pg_warehouse.query("SELECT * FROM fact_forecast")),
                len(pg_warehouse.query("SELECT * FROM fact_forecast_hierarchy")),
            )
            for _ in range(20)
        ]

    with ThreadPoolExecutor(max_workers=9) as executor:
        readers = [executor.submit(read_until_done) for _ in range(8)]
        writer = executor.submit(
            lambda: (start.wait(), pg_warehouse.publish_forecasts(*forecast_frames("run-2", 20.0)))
        )
        start.set()
        writer.result()
    observations = [pair for reader in readers for pair in reader.result()]
    assert observations
    assert set(observations) == {(1, 1)}
