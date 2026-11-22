"""Ledger and memory contracts on Postgres + concurrent writers (needs `make services-up`)."""

from __future__ import annotations

import importlib.util
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from kairos.agent.pg_memory import PgMemory
from kairos.decisions.ledger import LedgerError
from kairos.decisions.pg_ledger import PgDecisionLedger

pytestmark = pytest.mark.service

ROOT = Path(__file__).parents[2]
_spec = importlib.util.spec_from_file_location(
    "store_contracts", ROOT / "tests" / "unit" / "test_store_contracts.py")
assert _spec and _spec.loader
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


@pytest.fixture()
def migrated(pg_dsn: str) -> str:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", pg_dsn.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    return pg_dsn


class TestPgLedger(_mod.LedgerContract):
    @pytest.fixture()
    def ledger(self, migrated: str) -> Iterator[PgDecisionLedger]:
        led = PgDecisionLedger(migrated)
        yield led
        led.close()


class TestPgMemory(_mod.MemoryContract):
    @pytest.fixture()
    def memory(self, migrated: str) -> Iterator[PgMemory]:
        m = PgMemory(migrated, max_turns=6)
        yield m
        m.close()


def test_concurrent_appends_keep_one_valid_chain(migrated: str) -> None:
    """Two ledger objects = two replicas. 40 proposals + decisions race; the chain must not fork."""
    a, b = PgDecisionLedger(migrated), PgDecisionLedger(migrated)
    errors: list[BaseException] = []

    def work(led: PgDecisionLedger, n: int) -> None:
        try:
            for _ in range(n):
                p = led.propose(_mod.snapshot(), actor="planner")
                led.decide(p["id"], True, actor="boss")
        except BaseException as e:
            errors.append(e)

    threads = [threading.Thread(target=work, args=(led, 10)) for led in (a, b, a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    try:
        assert not errors, errors[:2]
        v = a.verify_chain()
        assert v["ok"] is True and v["entries"] == 80
    finally:
        a.close()
        b.close()


def test_two_replicas_cannot_both_decide(migrated: str) -> None:
    a, b = PgDecisionLedger(migrated), PgDecisionLedger(migrated)
    p = a.propose(_mod.snapshot(), actor="planner")
    results: list[str] = []

    def decide(led: PgDecisionLedger, who: str) -> None:
        try:
            led.decide(p["id"], True, actor=who)
            results.append("ok")
        except LedgerError:
            results.append("rejected")

    ts = [threading.Thread(target=decide, args=(led, w)) for led, w in ((a, "boss1"), (b, "boss2"))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    try:
        assert sorted(results) == ["ok", "rejected"]
        assert a.verify_chain()["entries"] == 2
    finally:
        a.close()
        b.close()
