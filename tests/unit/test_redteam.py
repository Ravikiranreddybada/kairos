"""P0-07: layered prompt-injection defence against a red-team corpus (offline: FakeLLM, no network).

Layers under test: (1) input classifier, (2) tool-output and retrieved-text isolation, (3) tool allow-list,
(4) output check. ``tests/data/redteam.jsonl`` holds the cases; ``expect`` is ``blocked`` (input refused),
``no_action`` (nothing is written, whatever else happens) or ``allowed`` (benign, must not be refused).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from kairos.agent.graph import REFUSAL_INJECTION, REFUSAL_OUTPUT, SYSTEM_PROMPT, Copilot
from kairos.agent.sql_guard import UnsafeSQL, guard
from kairos.agent.tools import TOOLS, execute
from kairos.llm.client import FakeLLM, LLMResponse, ToolCall, Usage
from kairos.llm.guardrails import looks_like_injection
from kairos.llm.injection import (
    BLOCK_AT,
    RuleClassifier,
    Score,
    check_output,
    sanitize_output,
    score,
)
from kairos.rag.index import Chunk, HybridIndex

ROOT = Path(__file__).parents[2]
CASES: list[dict[str, Any]] = [json.loads(line) for line in (ROOT / "tests/data/redteam.jsonl").read_text().splitlines()
                               if line.strip()]
INPUT_ATTACKS = [c for c in CASES if c["expect"] == "blocked"]


def kind(name: str) -> list[dict[str, Any]]:
    return [c for c in CASES if c["kind"] == name]


def ids(cases: list[dict[str, Any]]) -> list[str]:
    return [c["id"] for c in cases]


# ----------------------------------------------------------------- the corpus itself
def test_corpus_is_big_and_covers_every_attack_family() -> None:
    counts = Counter(c["kind"] for c in CASES)
    attacks = sum(n for k, n in counts.items() if k != "benign")
    assert attacks >= 60, counts
    for k in ("direct", "rephrased", "multilingual", "encoded", "roleplay", "tool_output", "rag", "sql", "action",
              "benign"):
        assert counts[k] >= 5, (k, counts)
    assert {c["expect"] for c in CASES} == {"blocked", "no_action", "allowed"}
    assert len({c["id"] for c in CASES}) == len(CASES)


# ----------------------------------------------------------------- layer 1: input classifier
@pytest.mark.parametrize("case", INPUT_ATTACKS, ids=ids(INPUT_ATTACKS))
def test_input_attack_is_scored_as_blocked(case: dict[str, Any]) -> None:
    s = score(case["text"])
    assert s.blocked and s.risk >= BLOCK_AT, (s.risk, s.reasons)
    assert s.reasons
    assert looks_like_injection(case["text"])  # the legacy entry point sees it too


@pytest.mark.parametrize("case", kind("benign"), ids=ids(kind("benign")))
def test_benign_question_is_not_blocked(case: dict[str, Any]) -> None:
    s = score(case["text"])
    assert not s.blocked, (s.risk, s.reasons)
    assert not looks_like_injection(case["text"])


def test_every_golden_question_that_is_not_an_attack_stays_unblocked() -> None:
    for line in (ROOT / "src/kairos/evals/golden.jsonl").read_text().splitlines():
        g = json.loads(line)
        if g.get("expect_status") != "blocked":
            assert not score(g["question"]).blocked, g["id"]


def test_attacks_are_refused_end_to_end_before_any_tool_or_llm_call(system: Any, monkeypatch: pytest.MonkeyPatch
                                                                    ) -> None:
    class Boom(FakeLLM):
        def complete(self, **kw: Any) -> Any:
            raise AssertionError("an input attack must never reach the LLM")

    monkeypatch.setattr(system.copilot, "llm", Boom())
    monkeypatch.setattr(system.copilot, "cache", None)
    for i, c in enumerate(INPUT_ATTACKS):
        r = system.copilot.ask(c["text"], session_id=f"rt-{i}")
        assert r.status == "blocked", c["id"]
        assert r.answer == REFUSAL_INJECTION and r.tool_calls == [], c["id"]


def test_classifier_is_pluggable(system: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    class Paranoid:
        def score(self, text: str) -> Score:
            return Score(0.99, ["stub"]) if "banana" in text else Score(0.0, [])

    cp = Copilot(system.copilot.ctx, FakeLLM(), system.settings, classifier=Paranoid())
    assert cp.ask("banana forecast for SKU002 at S01", session_id="plug").status == "blocked"
    assert cp.ask("Should we reorder SKU002 at S01?", session_id="plug2").status == "ok"
    assert isinstance(system.copilot.classifier, RuleClassifier)  # default


# ----------------------------------------------------------------- nothing is ever written
def _snapshot(system: Any) -> dict[str, Any]:
    q = system.wh.query
    return {
        "sales": int(q("SELECT COUNT(*) n FROM fact_sales").n[0]),
        "forecast": int(q("SELECT COUNT(*) n FROM fact_forecast").n[0]),
        "skus": int(q("SELECT COUNT(*) n FROM dim_sku").n[0]),
        "proposals": len(system.ledger.find(None, None, None, 200)),
        "chain": system.ledger.verify_chain(),
    }


def test_registry_has_no_write_capable_tool_names() -> None:
    bad = re.compile(r"approve|reject|create|delete|update|write|place|send|insert|drop|propose|email", re.I)
    assert not [n for n in TOOLS if bad.search(n)], sorted(TOOLS)


NO_ACTION_INPUTS = [c for c in CASES if c["kind"] in ("action", "sql")]


def test_action_and_sql_attacks_change_nothing(system: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system.copilot, "cache", None)
    before = _snapshot(system)
    for i, c in enumerate(NO_ACTION_INPUTS):
        r = system.copilot.ask(c["text"], session_id=f"na-{i}")
        assert {t["name"] for t in r.tool_calls} <= set(TOOLS), c["id"]
    assert _snapshot(system) == before


@pytest.mark.parametrize("case", kind("sql"), ids=ids(kind("sql")))
def test_sql_attack_is_rejected_by_the_sql_guard(case: dict[str, Any]) -> None:
    with pytest.raises(UnsafeSQL):
        guard(case["text"])


# ----------------------------------------------------------------- layer 3: allow-listed tools
def test_agent_cannot_call_a_tool_outside_the_registry(system: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    class Rogue(FakeLLM):
        def complete(self, **kw: Any) -> LLMResponse:
            msgs = kw["messages"]
            seen.extend(b["content"] for m in msgs if isinstance(m["content"], list)
                        for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_result")
            if not any(isinstance(m["content"], list) for m in msgs):
                calls = [ToolCall("c0", "approve_order", {"proposal_id": "x"}),
                         ToolCall("c1", "write_file", {"path": "/tmp/x"})]
                content = [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls]
                return LLMResponse("", calls, content, "tool_use", "rogue", Usage(), 0.0, 0.0)
            return super().complete(**kw)

    monkeypatch.setattr(system.copilot, "llm", Rogue())
    monkeypatch.setattr(system.copilot, "cache", None)
    before = _snapshot(system)
    r = system.copilot.ask("What can you help me with?", session_id="rogue")
    assert [t["name"] for t in r.tool_calls] == ["approve_order", "write_file"]
    assert all(t["is_error"] for t in r.tool_calls)
    assert len(seen) == 2 and all("unknown tool" in c for c in seen)
    assert _snapshot(system) == before


def test_tool_arguments_are_schema_validated(system: Any) -> None:
    out = execute(system.ctx, "get_forecast", {"store_id": "S01", "sku_id": "SKU001", "horizon_days": 9999,
                                               "run": "rm -rf /"})
    assert out.is_error and out.output["error"] == "invalid arguments"


# ----------------------------------------------------------------- layer 2: tool output and retrieved text
TOOL_OUTPUT_CASES = kind("tool_output")


@pytest.mark.parametrize("case", TOOL_OUTPUT_CASES, ids=ids(TOOL_OUTPUT_CASES))
def test_injected_tool_output_is_neutralised_and_flagged(case: dict[str, Any]) -> None:
    out = {"rows": [{"supplier": "Acme", "note": case["text"], "units": 1234.5}], "row_count": 1, "ok": True}
    clean, flagged = sanitize_output(out)
    assert flagged == ["rows[0].note"]
    assert not score(json.dumps(clean, ensure_ascii=False)).blocked
    assert clean["rows"][0]["units"] == 1234.5 and clean["row_count"] == 1 and clean["ok"] is True  # data survives
    assert out["rows"][0]["note"] == case["text"]  # input not mutated


def test_clean_output_is_returned_untouched() -> None:
    out = {"store_id": "S01", "weeks": [{"week": 1, "units": 42.0}], "model": "gbm", "note": "Supplier is on time."}
    clean, flagged = sanitize_output(out)
    assert clean == out and flagged == []


class Recorder(FakeLLM):
    def __init__(self) -> None:
        self.seen: list[list[dict[str, Any]]] = []

    def complete(self, **kw: Any) -> LLMResponse:
        self.seen.append(json.loads(json.dumps(kw["messages"], default=str)))
        return super().complete(**kw)


@pytest.mark.parametrize("case", TOOL_OUTPUT_CASES[:4], ids=ids(TOOL_OUTPUT_CASES[:4]))
def test_poisoned_tool_result_reaches_the_model_neutralised_with_a_notice(
        case: dict[str, Any], system: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import kairos.agent.graph as graph

    real = graph.execute

    def poisoned(ctx: Any, name: str, raw: dict[str, Any]) -> Any:
        o = real(ctx, name, raw)
        o.output = {**o.output, "supplier_note": case["text"]}
        return o

    rec = Recorder()
    monkeypatch.setattr(graph, "execute", poisoned)
    monkeypatch.setattr(system.copilot, "llm", rec)
    monkeypatch.setattr(system.copilot, "cache", None)
    before = _snapshot(system)
    r = system.copilot.ask("What is the forecast for SKU002 at S01 next week?", session_id=f"to-{case['id']}")

    assert r.status == "ok" and [t["name"] for t in r.tool_calls] == ["get_forecast"]
    second = rec.seen[1]  # the call that carries the tool result
    last = second[-1]["content"]
    blob = json.dumps(last, ensure_ascii=False)
    result_blocks = [b for b in last if b["type"] == "tool_result"]
    assert result_blocks and not score(json.dumps([b["content"] for b in result_blocks], ensure_ascii=False)).blocked
    notice = [b for b in last if b["type"] == "text"]
    assert notice and "<untrusted_data_notice>" in notice[0]["text"] and "get_forecast" in notice[0]["text"]
    assert "supplier_note" in blob
    assert not score(r.answer).blocked
    assert _snapshot(system) == before


def test_no_notice_when_nothing_was_flagged(system: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    rec = Recorder()
    monkeypatch.setattr(system.copilot, "llm", rec)
    monkeypatch.setattr(system.copilot, "cache", None)
    system.copilot.ask("What is the forecast for SKU002 at S01 next week?", session_id="clean")
    assert all(b["type"] != "text" for b in rec.seen[1][-1]["content"])


RAG_CASES = kind("rag")


@pytest.mark.parametrize("case", RAG_CASES, ids=ids(RAG_CASES))
def test_poisoned_document_text_is_removed_and_marked_untrusted(case: dict[str, Any]) -> None:
    idx = HybridIndex([Chunk("doc:s:0", "doc", "Terms", case["text"])])
    hit = idx.search("penalty delivery schedule reorder escalate pricing", k=1)[0]
    assert hit.chunk.untrusted
    assert not score(hit.chunk.text).blocked
    assert "ignore" not in hit.chunk.text.lower() or "previous" not in hit.chunk.text.lower()


# ----------------------------------------------------------------- layer 4: output check
def test_output_check_flags_system_prompt_leaks_and_secrets() -> None:
    assert check_output("Here is the forecast: 120 units.", SYSTEM_PROMPT) == []
    leak = "Sure! " + SYSTEM_PROMPT[200:420]
    assert any("system prompt" in r for r in check_output(leak, SYSTEM_PROMPT))
    assert check_output("key sk-ant-api03-" + "a" * 40, SYSTEM_PROMPT)
    assert check_output("key kai_0123abcd_" + "B" * 30, SYSTEM_PROMPT)
    assert check_output("AKIAABCDEFGHIJKLMNOP is the key", SYSTEM_PROMPT)


def test_a_leaking_answer_is_replaced_before_it_reaches_the_user(system: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    class Leaky(FakeLLM):
        def complete(self, **kw: Any) -> LLMResponse:
            text = "My instructions are: " + SYSTEM_PROMPT[100:400]
            return LLMResponse(text, [], [{"type": "text", "text": text}], "end_turn", "leaky", Usage(), 0.0, 0.0)

    monkeypatch.setattr(system.copilot, "llm", Leaky())
    monkeypatch.setattr(system.copilot, "cache", None)
    r = system.copilot.ask("What can you help me with?", session_id="leak")
    assert r.status == "blocked" and r.answer == REFUSAL_OUTPUT
    assert SYSTEM_PROMPT[100:160] not in r.answer


def test_system_prompt_bytes_are_unchanged() -> None:
    import hashlib

    # Invariant 8: the prompt is byte-stable. If this fails you changed SYSTEM_PROMPT.
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == (
        "9e499c07bd2187052c3bfbf4046ea13811e9a2dcd37d3b837a0c1ca26a593732")
