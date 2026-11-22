"""PgWarehouse runs the same contract as DuckDB (needs `make services-up`)."""

from __future__ import annotations

import importlib.util
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from kairos.data.pg_warehouse import PgWarehouse

pytestmark = pytest.mark.service

ROOT = Path(__file__).parents[2]
_spec = importlib.util.spec_from_file_location(
    "wh_contract", ROOT / "tests" / "unit" / "test_warehouse_contract.py")
assert _spec and _spec.loader
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
WarehouseContract = _mod.WarehouseContract


@pytest.fixture()
def migrated(pg_dsn: str) -> str:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", pg_dsn.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return pg_dsn


class TestPgContract(WarehouseContract):
    @pytest.fixture()
    def wh(self, migrated: str, tmp_path: Path) -> Iterator[PgWarehouse]:
        w = PgWarehouse(migrated, snapshot_path=tmp_path / "snap.duckdb", max_size=12)
        yield w
        w.close()


def test_snapshot_is_exported_after_publish(migrated: str, tmp_path: Path) -> None:
    from kairos.data.warehouse import Warehouse

    snap = tmp_path / "snap.duckdb"
    w = PgWarehouse(migrated, snapshot_path=snap)
    try:
        w.load(_mod.DS)
        w.publish_forecasts(*_mod._frames("r1"))
    finally:
        w.close()
    ro = Warehouse(snap, read_only=True)
    assert int(ro.query("SELECT COUNT(*) AS n FROM fact_forecast")["n"][0]) == 20
    assert len(ro.table("dim_sku")) == len(_mod.DS.skus)


def test_timeout_is_enforced(migrated: str) -> None:
    from kairos.data.warehouse import QueryTimeout

    w = PgWarehouse(migrated)
    try:
        with pytest.raises(QueryTimeout):
            w.query("SELECT pg_sleep(5)", timeout_s=0.2)
    finally:
        w.close()
