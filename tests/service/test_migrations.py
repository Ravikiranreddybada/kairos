from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

pytestmark = pytest.mark.service

ROOT = Path(__file__).parents[2]
BASELINE = {
    "dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory",
    "fact_forecast", "fact_forecast_hierarchy", "proposals", "audit", "turns", "prefs",
}


def _tables(dsn: str) -> set[str]:
    eng = sa.create_engine(dsn)
    try:
        return set(sa.inspect(eng).get_table_names()) - {"alembic_version"}
    finally:
        eng.dispose()


def test_upgrade_downgrade_upgrade(pg_dsn: str) -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", pg_dsn.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    assert _tables(pg_dsn) >= BASELINE
    command.downgrade(cfg, "base")
    assert not (BASELINE & _tables(pg_dsn))
    command.upgrade(cfg, "head")
    assert _tables(pg_dsn) >= BASELINE
    command.downgrade(cfg, "base")
