"""One tenant must never read or change another's rows, enforced by Postgres itself.

Connects as a plain role: a superuser would bypass row-level security and prove nothing.
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from kairos.agent.pg_memory import PgMemory
from kairos.data.pg_warehouse import PgWarehouse
from kairos.data.synthetic import generate
from kairos.decisions.ledger import LedgerError
from kairos.decisions.pg_ledger import PgDecisionLedger
from kairos.tenancy import DEFAULT_TENANT

pytestmark = pytest.mark.service

TABLES = (
    "dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory", "fact_receipts",
    "proposals", "audit", "turns", "prefs", "ingest_runs", "quarantine",
)
SNAPSHOT = {
    "run_id": "run-1",
    "decision": {"store_id": "S01", "sku_id": "SKU001", "order_qty": 12, "safety_stock": 3,
                 "inventory_position": 2},
}


@pytest.fixture
def app_dsn(pg_dsn):
    admin = create_engine(pg_dsn)
    with admin.begin() as conn:
        conn.execute(text(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kairos_rls_test') "
            "THEN CREATE ROLE kairos_rls_test LOGIN PASSWORD 'rls_test'; END IF; END $$"
        ))
        conn.execute(text("GRANT USAGE ON SCHEMA public TO kairos_rls_test"))
        conn.execute(text(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO kairos_rls_test"
        ))
        conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO kairos_rls_test"))
        for table in TABLES:  # reset the isolated test database
            conn.execute(text(f"DELETE FROM {table}"))
    admin.dispose()
    url = make_url(pg_dsn).set(username="kairos_rls_test", password="rls_test")
    return url.render_as_string(hide_password=False)


def test_rows_stay_with_their_tenant(app_dsn):
    ours = PgWarehouse(app_dsn, tenant_id=DEFAULT_TENANT)
    theirs = PgWarehouse(app_dsn, tenant_id="acme")
    try:
        ours.load(generate(n_stores=1, n_skus=2, days=100, seed=3))
        for table in ("dim_store", "dim_sku", "fact_sales", "fact_inventory", "fact_receipts"):
            assert len(ours.table(table)) > 0
            assert theirs.table(table).empty, table
            assert theirs.query(f"SELECT * FROM {table} WHERE tenant_id = ?", [DEFAULT_TENANT]).empty
        changed = theirs.query("UPDATE fact_inventory SET on_hand_units = -1 RETURNING store_id")
        assert changed.empty
        assert (ours.table("fact_inventory").on_hand_units >= 0).all()
    finally:
        ours.close()
        theirs.close()


def test_ledger_and_memory_stay_with_their_tenant(app_dsn):
    ours = PgDecisionLedger(app_dsn)
    theirs = PgDecisionLedger(app_dsn, tenant_id="acme")
    proposal = ours.propose(SNAPSHOT, "planner-a")
    with pytest.raises((LedgerError, KeyError)):
        theirs.get(proposal["id"])
    with pytest.raises((LedgerError, KeyError)):
        theirs.decide(proposal["id"], True, "planner-b")
    assert theirs.verify_chain()["entries"] == 0

    mine = PgMemory(app_dsn)
    other = PgMemory(app_dsn, tenant_id="acme")
    mine.append("shared-session", "our question", "our answer")
    assert other.history("shared-session") == []
