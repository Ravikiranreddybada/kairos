"""One contract per shared-state store. Local implementations run here; shared ones in tests/service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from kairos.agent.memory import Memory
from kairos.data.stores import ArtifactStore, LedgerStore, LocalArtifactStore, MemoryStore
from kairos.decisions.ledger import DecisionLedger, LedgerError
from kairos.forecasting.registry import Registry


def snapshot(qty: float = 100.0, sku: str = "SKU002") -> dict[str, Any]:
    return {"run_id": "run-1", "decision": {
        "store_id": "S01", "sku_id": sku, "order_qty": qty, "reorder_point": 90.0, "safety_stock": 50.0,
        "inventory_position": 80.0, "stockout_probability": 0.05, "service_level": 0.95,
        "rationale": "test"}}


class LedgerContract:
    """Subclasses provide the `ledger` fixture: an EMPTY LedgerStore."""

    def test_propose_approve_outcome_flow(self, ledger: LedgerStore) -> None:
        p = ledger.propose(snapshot(), actor="planner")
        assert p["status"] == "pending" and p["recommended_qty"] == 100.0
        a = ledger.decide(p["id"], True, actor="boss", qty=120.0, reason="promo")
        assert a["status"] == "approved" and a["final_qty"] == 120.0
        o = ledger.record_outcome(p["id"], 150.0, actor="planner")
        assert o["hindsight_ideal_qty"] == 120.0  # 150 + 50 - 80
        assert [e["action"] for e in ledger.audit_log(p["id"])] == ["proposed", "approved", "outcome"]
        assert ledger.verify_chain()["ok"] is True

    def test_four_eyes_rule(self, ledger: LedgerStore) -> None:
        p = ledger.propose(snapshot(), actor="planner")
        with pytest.raises(LedgerError, match="four-eyes"):
            ledger.decide(p["id"], True, actor="planner")

    def test_cannot_decide_twice(self, ledger: LedgerStore) -> None:
        p = ledger.propose(snapshot(), actor="planner")
        ledger.decide(p["id"], False, actor="boss", reason="no")
        with pytest.raises(LedgerError, match="already"):
            ledger.decide(p["id"], True, actor="boss2")

    def test_override_needs_reason(self, ledger: LedgerStore) -> None:
        p = ledger.propose(snapshot(), actor="planner")
        with pytest.raises(LedgerError, match="reason"):
            ledger.decide(p["id"], True, actor="boss", qty=5.0)

    def test_find_and_lessons(self, ledger: LedgerStore) -> None:
        for sku in ("SKU001", "SKU002"):
            p = ledger.propose(snapshot(sku=sku), actor="planner")
            ledger.decide(p["id"], True, actor="boss", qty=130.0, reason="x")
        assert len(ledger.find(sku_id="SKU001")) == 1
        assert len(ledger.find(status="approved")) == 2
        assert {x["sku_id"] for x in ledger.lessons()} == {"SKU001", "SKU002"}

    def test_chain_valid_after_many_events(self, ledger: LedgerStore) -> None:
        for _ in range(5):
            p = ledger.propose(snapshot(), actor="planner")
            ledger.decide(p["id"], True, actor="boss")
        v = ledger.verify_chain()
        assert v["ok"] is True and v["entries"] == 10


class MemoryContract:
    """Subclasses provide the `memory` fixture: an EMPTY MemoryStore."""

    def test_history_is_ordered_and_bounded(self, memory: MemoryStore) -> None:
        for i in range(10):
            memory.append("s1", f"q{i}", f"a{i}")
        h = memory.history("s1")
        assert len(h) == 2 * memory.max_turns
        assert h[-2:] == [{"role": "user", "content": "q9"}, {"role": "assistant", "content": "a9"}]
        assert memory.history("other") == []

    def test_learn_and_prefs_per_session(self, memory: MemoryStore) -> None:
        assert memory.learn("s1", "our target service level is 97%") == {"service_level": "0.97"}
        memory.learn("s1", "use a service level of 99%")  # upsert, not a duplicate-key error
        assert memory.prefs("s1") == {"service_level": "0.99"}
        assert memory.prefs("s2") == {}


class ArtifactContract:
    """Subclasses provide `artifacts` (an EMPTY ArtifactStore) and `registry` (a Registry using it)."""

    def test_store_roundtrip(self, artifacts: ArtifactStore) -> None:
        artifacts.put("a/b.txt", b"hello")
        assert artifacts.exists("a/b.txt") and not artifacts.exists("a/c.txt")
        assert artifacts.get("a/b.txt") == b"hello"
        assert artifacts.list_prefix("a/") == ["a/b.txt"]

    def test_save_promote_rollback(self, registry: Registry) -> None:
        assert registry.champion() is None
        registry.save_run("r1", {"spec": {"m": 1}}, {"calibrator.json": json.dumps({"q": 1})})
        registry.promote("r1", "first")
        registry.save_run("r2", {"spec": {"m": 2}}, {"lightgbm.txt": b"booster-bytes"})
        registry.promote("r2", "better")
        assert registry.champion() == "r2"
        assert registry.load_manifest("r2")["spec"] == {"m": 2}
        assert registry.read_file("r1", "calibrator.json") == '{"q": 1}'
        assert (registry.run_dir("r2") / "lightgbm.txt").read_bytes() == b"booster-bytes"
        assert registry.rollback() == "r1" and registry.champion() == "r1"
        assert registry.list_runs() == ["r1", "r2"]

    def test_runs_are_immutable(self, registry: Registry) -> None:
        registry.save_run("r1", {"spec": {}}, {})
        with pytest.raises(FileExistsError):
            registry.save_run("r1", {"spec": {"changed": True}}, {})


class TestLocalLedger(LedgerContract):
    @pytest.fixture()
    def ledger(self) -> DecisionLedger:
        return DecisionLedger(":memory:")


class TestLocalMemory(MemoryContract):
    @pytest.fixture()
    def memory(self) -> Memory:
        return Memory(":memory:", max_turns=6)


class TestLocalArtifacts(ArtifactContract):
    @pytest.fixture()
    def artifacts(self, tmp_path: Path) -> ArtifactStore:
        return LocalArtifactStore(tmp_path / "store")

    @pytest.fixture()
    def registry(self, tmp_path: Path) -> Registry:
        return Registry(tmp_path / "reg")
