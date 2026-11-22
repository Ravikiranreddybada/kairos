"""E-14: the audit chain survives real concurrent processes on Postgres (needs `make services-up`)."""

from __future__ import annotations

import multiprocessing as mp
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from psycopg import connect

from kairos.cli import main as cli_main
from kairos.config import get_settings
from kairos.decisions.pg_ledger import PgDecisionLedger

pytestmark = pytest.mark.service

ROOT = Path(__file__).parents[2]
PROCS, PER_PROC = 4, 50


def _snapshot(sku: str) -> dict[str, object]:
    return {"run_id": "run-1", "decision": {
        "store_id": "S01", "sku_id": sku, "order_qty": 10.0, "reorder_point": 9.0, "safety_stock": 5.0,
        "inventory_position": 8.0, "stockout_probability": 0.05, "service_level": 0.95, "rationale": "t"}}


def _worker(dsn: str, n: int, tag: int) -> None:  # runs in a child process
    led = PgDecisionLedger(dsn, max_size=2)
    try:
        for i in range(n):
            led.propose(_snapshot(f"SKU{tag}{i}"), actor=f"planner{tag}")
    finally:
        led.close()


@pytest.fixture()
def migrated(pg_dsn: str) -> str:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", pg_dsn.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return pg_dsn


def _raw(dsn: str) -> str:
    return dsn.replace("postgresql+psycopg://", "postgresql://", 1)


def test_four_processes_fifty_appends_each(migrated: str) -> None:
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_worker, args=(migrated, PER_PROC, i)) for i in range(PROCS)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(timeout=120)
    assert all(p.exitcode == 0 for p in procs), [p.exitcode for p in procs]

    led = PgDecisionLedger(migrated)
    try:
        v = led.verify_chain()
    finally:
        led.close()
    assert v["ok"] is True and v["entries"] == PROCS * PER_PROC
    with connect(_raw(migrated)) as con:
        seqs = [r[0] for r in con.execute("SELECT seq FROM audit ORDER BY seq").fetchall()]
    assert seqs == list(range(seqs[0], seqs[0] + PROCS * PER_PROC)), "gap in audit seq"


def test_ledger_verify_cli_exit_codes(migrated: str, monkeypatch: pytest.MonkeyPatch,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("KAIROS_LEDGER_BACKEND", "postgres")
    monkeypatch.setenv("KAIROS_PG_DSN", migrated)
    get_settings.cache_clear()
    try:
        led = PgDecisionLedger(migrated)
        led.propose(_snapshot("SKU1"), actor="planner")
        led.propose(_snapshot("SKU2"), actor="planner")
        led.close()
        assert cli_main(["ledger-verify"]) == 0
        assert '"ok": true' in capsys.readouterr().out

        with connect(_raw(migrated), autocommit=True) as con:  # tamper with the first row
            con.execute("UPDATE audit SET actor='mallory' WHERE seq=(SELECT MIN(seq) FROM audit)")
        assert cli_main(["ledger-verify"]) == 1
        assert '"ok": false' in capsys.readouterr().out
    finally:
        get_settings.cache_clear()
