import pytest

pytestmark = pytest.mark.service


def test_baseline_upgrade_downgrade_upgrade(pg_dsn, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text

    monkeypatch.setenv("KAIROS_PG_DSN", pg_dsn)
    cfg = Config("alembic.ini")
    engine = create_engine(pg_dsn)
    expected = {"dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory",
                "fact_forecast", "fact_forecast_hierarchy", "proposals", "audit", "turns", "prefs"}
    try:
        command.upgrade(cfg, "head")
        assert expected <= set(inspect(engine).get_table_names())
        assert {"tenant_id", "date", "store_id", "sku_id", "yhat", "lo", "hi", "model", "run_id"} == {
            c["name"] for c in inspect(engine).get_columns("fact_forecast")}
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO dim_store (store_id, region, size_factor) VALUES ('S99', 'test', 1.0)"))
        command.upgrade(cfg, "head")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM dim_store WHERE store_id = 'S99'")).scalar_one() == 1
        command.downgrade(cfg, "base")
        assert not expected.intersection(inspect(engine).get_table_names())
        command.upgrade(cfg, "head")
        assert expected <= set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
