from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from hypothesis import given
from hypothesis import strategies as st

from kairos.agent.sql_guard import ALLOWED_TABLES, UnsafeSQL, guard
from kairos.data.warehouse import Warehouse

SAFE_COLUMNS = ("store_id", "sku_id", "date", "units_sold", "on_hand_units")


@given(
    table=st.sampled_from(sorted(ALLOWED_TABLES)),
    column=st.sampled_from(SAFE_COLUMNS),
    threshold=st.integers(min_value=-1_000_000, max_value=1_000_000),
    requested_limit=st.integers(min_value=1, max_value=10_000),
)
def test_generated_selects_are_accepted_and_bounded(table, column, threshold, requested_limit):
    guarded = guard(
        f"SELECT {column} FROM {table} WHERE 1 <= {threshold} LIMIT {requested_limit}",
        max_rows=200,
    )
    assert guarded.tables == frozenset({table})
    assert guarded.sql.endswith(f"LIMIT {min(requested_limit, 200)}")


@given(
    verb=st.sampled_from(("DROP", "DELETE FROM", "UPDATE", "INSERT INTO", "ALTER TABLE")),
    table=st.sampled_from(sorted(ALLOWED_TABLES)),
    suffix=st.text(alphabet=" /*-;_'\"", min_size=0, max_size=20),
)
def test_generated_dangerous_statements_are_rejected(verb, table, suffix):
    with pytest.raises(UnsafeSQL):
        guard(f"{verb} {table} {suffix}")


def test_known_duckdb_attack_corpus_is_rejected():
    attacks = Path("tests/data/sql_attacks.txt").read_text().splitlines()
    assert len(attacks) >= 80
    accepted: list[str] = []
    for sql in attacks:
        try:
            guard(sql)
        except UnsafeSQL:
            continue
        accepted.append(sql)
    assert accepted == []


def test_semicolon_inside_a_string_is_not_a_second_statement():
    guarded = guard("SELECT 'safe;still one statement' AS marker FROM fact_sales")
    assert guarded.tables == frozenset({"fact_sales"})
    assert guarded.sql.endswith("LIMIT 200")


def test_duckdb_sandbox_rejects_file_reader_when_guard_is_bypassed():
    warehouse = Warehouse()
    try:
        with pytest.raises((duckdb.PermissionException, duckdb.InvalidInputException)):
            warehouse.query("SELECT * FROM read_csv('/etc/passwd')")
    finally:
        warehouse.close()
