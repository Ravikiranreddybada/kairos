from __future__ import annotations

from kairos.agent.graph import Copilot
from kairos.agent.tools import tool_definitions
from kairos.config import Settings
from kairos.flags import FlagSet
from kairos.llm.client import FakeLLM


def test_percentage_bucketing_is_deterministic_and_distributes_subjects():
    flags = FlagSet({"challenger_serving_pct": 50})
    first = [flags.enabled("challenger_serving_pct", tenant=f"tenant-{i}") for i in range(200)]
    second = [FlagSet({"challenger_serving_pct": 50}).enabled(
        "challenger_serving_pct", tenant=f"tenant-{i}"
    ) for i in range(200)]
    assert first == second
    assert 70 <= sum(first) <= 130


def test_tenant_override_wins_over_default_and_rollout():
    flags = FlagSet({
        "agent_strong_tier": {
            "default": False,
            "rollout_pct": 0,
            "tenants": {"priority-tenant": True, "blocked-tenant": False},
        }
    })
    assert flags.enabled("agent_strong_tier", tenant="priority-tenant")
    assert not flags.enabled("agent_strong_tier", tenant="blocked-tenant")
    assert not flags.enabled("agent_strong_tier", tenant="ordinary-tenant")


def test_unknown_flag_defaults_off():
    assert not FlagSet({}).enabled("missing", tenant="tenant-a", user="user-a")


def test_gated_tool_is_absent_and_remaining_definitions_stay_sorted():
    flags = FlagSet({"new_tool_run_sql": False})
    enabled = flags.enabled_tools({definition["name"] for definition in tool_definitions()}, tenant="tenant-a")
    definitions = tool_definitions(enabled)
    names = [definition["name"] for definition in definitions]
    assert "run_sql" not in names
    assert names == sorted(names)


def test_copilot_builds_request_local_flag_context_without_mutating_shared_context(system):
    settings = Settings(env="test", flags={"new_tool_run_sql": False, "agent_strong_tier": True})
    copilot = Copilot(system.ctx, FakeLLM(), settings)
    state = {"session_id": "tenant-a", "prefs": {}, "question": "forecast S01 SKU002"}

    request_context = copilot._session_ctx(state)
    route = copilot._route(state)

    assert request_context is not system.ctx
    assert request_context.enabled_tools is not None
    assert "run_sql" not in request_context.enabled_tools
    assert system.ctx.enabled_tools is None
    assert route["tier"] == "strong"
