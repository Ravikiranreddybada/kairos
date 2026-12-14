from concurrent.futures import ThreadPoolExecutor

import pytest

from kairos.agent.pg_memory import PgMemory
from kairos.decisions.ledger import LedgerError
from kairos.decisions.pg_ledger import PgDecisionLedger


def assert_ledger_contract(ledger):
    snapshot = {
        "run_id": "run-1",
        "decision": {
            "store_id": "S01",
            "sku_id": "SKU001",
            "order_qty": 12,
            "safety_stock": 3,
            "inventory_position": 2,
        },
    }
    proposal = ledger.propose(snapshot, "planner-a")
    with pytest.raises(LedgerError, match="four-eyes"):
        ledger.decide(proposal["id"], True, "planner-a")
    ledger.decide(proposal["id"], True, "planner-b")
    ledger.record_outcome(proposal["id"], 9, "planner-c")
    assert ledger.verify_chain()["ok"] is True


def assert_memory_contract(memory):
    memory.append("session-1", "hello", "hi")
    assert memory.history("session-1") == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
    ]
    assert memory.learn("session-1", "our service level is 98%") == {"service_level": "0.98"}
    assert memory.prefs("session-1") == {"service_level": "0.98"}


@pytest.mark.service
def test_postgres_ledger_and_memory_contracts(pg_dsn):
    ledger = PgDecisionLedger(pg_dsn)
    memory = PgMemory(pg_dsn, max_turns=1)
    ledger.clear()
    memory.clear()
    assert_ledger_contract(ledger)
    assert_memory_contract(memory)


@pytest.mark.service
def test_concurrent_postgres_appends_keep_one_chain(pg_dsn):
    ledger = PgDecisionLedger(pg_dsn)
    ledger.clear()

    def propose(index: int) -> str:
        snapshot = {
            "run_id": "run-1",
            "decision": {
                "store_id": "S01",
                "sku_id": f"SKU{index:03d}",
                "order_qty": 10,
                "safety_stock": 2,
                "inventory_position": 1,
            },
        }
        return ledger.propose(snapshot, f"planner-{index}")["id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(propose, range(2)))

    chain = ledger.verify_chain()
    assert len(set(ids)) == 2
    assert chain["ok"] is True
    assert chain["entries"] == 2


@pytest.mark.service
def test_order_tracking_and_settings_persist_across_reopen(pg_dsn, tmp_path):
    import uuid

    from kairos.config import Settings
    from kairos.inventory.settings import PlanningSettings, PolicySettingsStore

    sku = "TEST-" + uuid.uuid4().hex[:8]
    ledger = PgDecisionLedger(pg_dsn)
    try:
        proposal = ledger.propose({
            "decision": {"store_id": "S01", "sku_id": sku, "order_qty": 14},
        }, "planner-a")
        pid = proposal["id"]
        ledger.decide(pid, True, "approver-b")
        with pytest.raises(LedgerError, match="mark the order placed"):
            ledger.track_order(pid, True, "planner-a")
        ledger.track_order(pid, False, "planner-a")
    finally:
        ledger.close()
    reopened = PgDecisionLedger(pg_dsn)
    try:
        assert reopened.get(pid)["ordered_at"]
        assert reopened.track_order(pid, True, "planner-a")["received_at"]
        assert reopened.verify_chain()["ok"]
    finally:
        reopened.close()

    settings = Settings(env="test", data_dir=tmp_path, pg_dsn=pg_dsn, ledger_backend="postgres")
    value = PlanningSettings(lead_time_days=7, pack_size=4, service_level=.975)
    PolicySettingsStore(settings).save("S01", sku, value)
    assert PolicySettingsStore(settings).list("S01")[("S01", sku)] == value
    assert ("S01", sku) not in PolicySettingsStore(settings.for_tenant("settings-other")).list("S01")
