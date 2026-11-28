import json

import pytest

from kairos.agent.memory import Memory
from kairos.data.stores import LedgerStore, MemoryStore
from kairos.decisions.ledger import DecisionLedger, LedgerError
from kairos.forecasting.registry import LocalArtifactStore, Registry


def _snapshot() -> dict[str, object]:
    return {
        "run_id": "run-1",
        "decision": {
            "store_id": "S01",
            "sku_id": "SKU001",
            "order_qty": 12.0,
            "reorder_point": 8.0,
            "safety_stock": 3.0,
            "inventory_position": 2.0,
            "stockout_probability": 0.1,
            "service_level": 0.95,
            "rationale": "contract test",
        },
    }


def assert_ledger_contract(ledger: LedgerStore) -> None:
    proposal = ledger.propose(_snapshot(), "planner-a")
    with pytest.raises(LedgerError, match="four-eyes"):
        ledger.decide(proposal["id"], True, "planner-a")
    approved = ledger.decide(proposal["id"], True, "planner-b", qty=10, reason="counted stock")
    outcome = ledger.record_outcome(proposal["id"], 9, "planner-c")
    assert approved["status"] == "approved"
    assert outcome["actual_demand"] == 9
    assert ledger.verify_chain()["ok"] is True
    assert [row["action"] for row in ledger.audit_log(proposal["id"])] == [
        "proposed",
        "approved",
        "outcome",
    ]


def assert_memory_contract(memory: MemoryStore) -> None:
    memory.append("session-1", "hello", "hi")
    memory.append("session-1", "our service level is 98%", "noted")
    assert memory.history("session-1")[-2:] == [
        {"role": "user", "content": "our service level is 98%"},
        {"role": "assistant", "content": "noted"},
    ]
    assert memory.learn("session-1", "our service level is 98%") == {"service_level": "0.98"}
    assert memory.prefs("session-1") == {"service_level": "0.98"}


def test_local_ledger_and_memory_contracts(tmp_path):
    ledger = DecisionLedger(tmp_path / "ledger.sqlite")
    memory = Memory(tmp_path / "memory.sqlite", max_turns=1)
    assert isinstance(ledger, LedgerStore)
    assert isinstance(memory, MemoryStore)
    assert_ledger_contract(ledger)
    assert_memory_contract(memory)


def test_local_registry_contract(tmp_path):
    registry = Registry(LocalArtifactStore(tmp_path / "registry"))
    registry.save_run("run-a", {"spec": {"regular": "naive"}}, {"model.txt": "a"})
    registry.save_run("run-b", {"spec": {"regular": "gbm"}}, {"model.txt": "b"})
    registry.promote("run-a", "first")
    registry.promote("run-b", "better")
    assert registry.champion() == "run-b"
    assert registry.rollback() == "run-a"
    assert registry.list_runs() == ["run-a", "run-b"]
    assert json.loads(registry.read_file("run-a", "manifest.json"))["run_id"] == "run-a"
