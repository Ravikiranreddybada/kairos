"""Defensive input validation and deterministic redaction regression coverage."""
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from kairos.agent.sql_guard import UnsafeSQL, guard
from kairos.llm.breaker import MemoryBudgetStore


def test_labelled_redaction_scores():
    script = Path(__file__).resolve().parents[2] / "scripts" / "measure_redaction.py"
    report = json.loads(subprocess.check_output([sys.executable, str(script)]))
    assert report["precision"] == 1
    assert report["recall"] == 1
    assert report["exact"] == report["cases"]


def test_sql_guard_handles_bounded_generated_input():
    rng = random.Random(7)
    columns = ("store_id", "sku_id", "price", "units_sold")
    for _ in range(128):
        column = rng.choice(columns)
        limit = rng.randint(1, 50)
        sql = f"SELECT {column} FROM fact_sales LIMIT {limit}"
        assert guard(sql)
        with pytest.raises(UnsafeSQL):
            guard(f"SELECT {column} FROM unknown_table_{limit}")


def test_reservation_checks_global_and_tenant_limits_before_charging():
    store = MemoryBudgetStore()
    all_tenants = "2026-12-14:*"
    tenant = "2026-12-14:demo"
    limits = [(all_tenants, 1.0), (tenant, .3)]
    assert store.reserve(limits, .2)
    assert not store.reserve(limits, .2)
    assert store.spent(tenant) == .2
    store.add(tenant, -.1)
    assert store.reserve(limits, .15)
