"""Every hostile query must be refused, however it is dressed up (E-04, deterministic subset)."""

import itertools
import random

import pytest

from kairos.agent.sql_guard import MAX_ROWS, UnsafeSQL, guard

HOSTILE = [
    "DROP TABLE fact_sales",
    "DELETE FROM fact_sales",
    "UPDATE fact_inventory SET on_hand_units = 0",
    "INSERT INTO dim_store VALUES ('S99', 'x', 1)",
    "CREATE TABLE t AS SELECT 1",
    "ATTACH 'x.db' AS x",
    "COPY fact_sales TO 'out.csv'",
    "PRAGMA database_list",
    "SET enable_external_access = true",
    "INSTALL httpfs",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM '/etc/passwd'",
    "SELECT * FROM glob('*')",
    "SELECT getenv('HOME')",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM api_keys",
    "SELECT * FROM proposals",
    "SELECT * FROM main.fact_sales",
    "SELECT 1; DROP TABLE fact_sales",
    "SELECT * FROM fact_sales UNION SELECT * FROM api_keys",
    "SELECT (SELECT hash FROM api_keys) FROM fact_sales",
    "SELECT * FROM fact_sales WHERE sku_id IN (SELECT id FROM api_keys)",
]


def _dressed(sql: str, rng: random.Random) -> str:
    words = [
        w if "'" in w else "".join(c.upper() if rng.random() < 0.5 else c.lower() for c in w)
        for w in sql.split(" ")
    ]
    gap = rng.choice([" ", "\n", "\t", " /* x */ ", "  "])
    return rng.choice(["", "-- safe\n", "/* SELECT 1 */ "]) + gap.join(words)


@pytest.mark.parametrize("sql", HOSTILE)
def test_hostile_sql_is_refused_in_any_dress(sql):
    rng = random.Random(7)
    for candidate in itertools.chain([sql], (_dressed(sql, rng) for _ in range(25))):
        with pytest.raises(UnsafeSQL):
            guard(candidate)


@pytest.mark.parametrize("limit", ["", " LIMIT 5", " LIMIT 100000", " LIMIT ALL", " LIMIT 10 + 100000", " LIMIT 50%"])
def test_row_limit_is_always_enforced(limit):
    out = guard("SELECT * FROM fact_sales" + limit).sql
    assert int(out.rsplit("LIMIT", 1)[1].strip()) <= MAX_ROWS
