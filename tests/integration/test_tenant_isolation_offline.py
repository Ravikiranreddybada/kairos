"""Tenant isolation, in-process (P0-15, ADR-0030): DuckDB/SQLite mode, one file set per tenant.

Tenant ``acme`` deliberately reuses the SAME store/SKU ids as the default tenant (S01, SKU001..) with different
data, so any mix-up shows up as a wrong number, not as a harmless 404. Every assertion compares with the
tenant's own truth, not with a hard-coded value.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from kairos.agent.tools import TOOLS, execute
from kairos.api.keystore import MemoryKeyStore, Principal
from kairos.bootstrap import System
from kairos.config import Settings, TenantQuota, validate_tenant_id
from kairos.data.synthetic import generate
from kairos.forecasting.pipeline import train
from kairos.llm.client import FakeLLM, LLMResponse, LLMUnavailable, TenantBudgetLLM

pytestmark = pytest.mark.slow

TENANT = "acme"
Keys = dict[str, dict[str, str]]


@pytest.fixture(scope="module")
def acme(system: System) -> System:
    """A second tenant with its own warehouse, champion, ledger and memory."""
    t = system.for_tenant(TENANT)
    t.wh.load(generate(n_stores=1, n_skus=3, days=420, seed=5))
    train(t.wh, t.settings)
    return t


@pytest.fixture()
def keys(system: System, acme: System, monkeypatch: pytest.MonkeyPatch) -> Keys:
    from kairos.api.main import app

    ks = MemoryKeyStore()
    out: Keys = {}
    for tenant in ("default", TENANT):
        for role, scopes in (("planner", {"read"}), ("approver", {"read", "approve"}), ("admin", {"read", "admin"})):
            _, secret = ks.create(scopes=scopes, subject=f"{tenant}-{role}", tenant_id=tenant)
            out.setdefault(tenant, {})[role] = secret
    monkeypatch.setattr(app.state, "system", system, raising=False)
    monkeypatch.setattr(app.state, "keystore", ks, raising=False)
    return out


@pytest.fixture()
def client(keys: Keys) -> Iterator[TestClient]:
    from kairos.api.main import app

    with TestClient(app) as c:
        yield c


def h(keys: Keys, tenant: str, role: str = "planner") -> dict[str, str]:
    return {"X-API-Key": keys[tenant][role]}


def _truth(system: System, sql: str) -> int:
    return int(system.wh.query(sql).iloc[0, 0])


# ------------------------------------------------------------------ resolution
def test_default_tenant_is_the_root_system_with_the_legacy_layout(system: System) -> None:
    assert system.for_tenant("default") is system
    s = system.settings
    assert s.for_tenant("default").warehouse_path == s.warehouse_path
    assert s.for_tenant("default").registry_dir == s.registry_dir
    assert s.for_tenant("default").memory_path == s.memory_path
    assert s.for_tenant("default").decisions_path == s.decisions_path


def test_each_tenant_gets_separate_resources(system: System, acme: System) -> None:
    assert system.for_tenant(TENANT) is acme  # cached
    assert acme.wh is not system.wh and acme.ledger is not system.ledger
    assert acme.copilot.memory is not system.copilot.memory and acme.copilot.cache is not system.copilot.cache
    assert acme.settings.warehouse_path != system.settings.warehouse_path
    assert acme.settings.registry_dir != system.settings.registry_dir
    assert acme.settings.tenant_id == TENANT
    assert acme.settings.warehouse_path.is_relative_to(system.settings.data_dir / "tenants" / TENANT)


@pytest.mark.parametrize("bad", ["../x", "a/b", "A", "x" * 64, "", " x", "x y", ".hidden", "-x", "x\n"])
def test_unsafe_tenant_ids_are_rejected_everywhere(bad: str, system: System) -> None:
    with pytest.raises(ValueError, match="tenant"):
        validate_tenant_id(bad)
    with pytest.raises(ValueError, match="tenant"):
        system.settings.for_tenant(bad)
    with pytest.raises(ValueError, match="tenant"):
        system.for_tenant(bad)
    with pytest.raises(ValueError, match="tenant"):
        MemoryKeyStore().create(scopes={"read"}, subject="s", tenant_id=bad)
    with pytest.raises(ValueError, match="tenant"):
        Principal("id", bad, frozenset({"read"}), "s", "jwt")  # a JWT claim becomes a Principal: same check


@pytest.mark.parametrize("ok", ["default", "acme", "a", "tenant-1", "t_2", "0abc"])
def test_safe_tenant_ids_are_accepted(ok: str) -> None:
    assert validate_tenant_id(ok) == ok


# ------------------------------------------------------------------ data + models
def test_sql_tool_sees_only_its_own_tenants_rows(system: System, acme: System) -> None:
    q = {"query": "SELECT COUNT(*) AS n FROM fact_sales"}
    a = execute(system.ctx, "run_sql", q).output["rows"][0]["n"]
    b = execute(acme.ctx, "run_sql", q).output["rows"][0]["n"]
    assert a == _truth(system, "SELECT COUNT(*) FROM fact_sales")
    assert b == _truth(acme, "SELECT COUNT(*) FROM fact_sales")
    assert a != b
    stores_b = execute(acme.ctx, "run_sql", {"query": "SELECT DISTINCT store_id FROM fact_sales"}).output["rows"]
    assert [r["store_id"] for r in stores_b] == ["S01"]  # the default tenant has S01 and S02


def test_sql_tool_cannot_reach_files_or_a_tenant_column(acme: System) -> None:
    assert execute(acme.ctx, "run_sql", {"query": "SELECT * FROM read_csv('/etc/passwd')"}).is_error
    assert execute(acme.ctx, "run_sql", {"query": "SELECT * FROM fact_sales WHERE tenant_id = 'default'"}).is_error


def test_forecast_tool_uses_the_tenants_own_champion_and_data(system: System, acme: System) -> None:
    args = {"store_id": "S01", "sku_id": "SKU001", "horizon_days": 7}
    a, b = execute(system.ctx, "get_forecast", args), execute(acme.ctx, "get_forecast", args)
    assert not a.is_error and not b.is_error, (a.output, b.output)
    assert a.output["run_id"] == system.forecasts.data_version
    assert b.output["run_id"] == acme.forecasts.data_version
    assert a.output["run_id"] != b.output["run_id"]
    assert a.output["weekly"] != b.output["weekly"]


def test_a_store_that_only_exists_for_one_tenant_is_unknown_to_the_other(system: System, acme: System) -> None:
    args = {"store_id": "S02", "sku_id": "SKU001", "horizon_days": 7}
    assert not execute(system.ctx, "get_forecast", args).is_error
    out = execute(acme.ctx, "get_forecast", args)
    assert out.is_error and "S02" in json.dumps(out.output)
    assert execute(acme.ctx, "get_forecast", {**args, "store_id": "S01", "sku_id": "SKU006"}).is_error


def test_training_one_tenant_never_moves_anothers_champion(system: System, acme: System) -> None:
    before_default, before_acme = system.forecasts.data_version, acme.forecasts.data_version
    train(acme.wh, acme.settings)  # a new run for acme
    assert system.forecasts.data_version == before_default
    assert acme.forecasts.data_version != before_acme
    assert system.settings.registry_dir != acme.settings.registry_dir


def test_tools_cannot_be_pointed_at_a_tenant_by_the_model(system: System) -> None:
    for tool in TOOLS.values():
        assert not any("tenant" in p for p in tool.model.model_json_schema().get("properties", {}))
    # an injected `tenant_id` argument is ignored: the data is still the context's own tenant
    out = execute(system.ctx, "get_forecast",
                  {"store_id": "S02", "sku_id": "SKU001", "horizon_days": 7, "tenant_id": TENANT})
    assert not out.is_error


def test_per_request_context_is_a_copy_that_keeps_the_tenant_resources(acme: System) -> None:
    state: Any = {"session_id": "x"}
    ctx = acme.copilot._session_ctx(state)
    assert ctx.wh is acme.ctx.wh and ctx.forecasts is acme.forecasts and ctx.ledger is acme.ledger
    assert ctx is not acme.ctx  # a copy: the shared context is never mutated (ADR-0016)


# ------------------------------------------------------------------ REST
def test_rest_forecast_and_model_card_are_per_tenant(client: TestClient, keys: Keys, system: System,
                                                     acme: System) -> None:
    a = client.get("/v1/model", headers=h(keys, "default")).json()
    b = client.get("/v1/model", headers=h(keys, TENANT)).json()
    assert a["run_id"] == system.forecasts.data_version and b["run_id"] == acme.forecasts.data_version
    assert a["run_id"] != b["run_id"]
    assert client.get("/v1/forecast/S02/SKU001", headers=h(keys, "default")).status_code == 200
    assert client.get("/v1/forecast/S02/SKU001", headers=h(keys, TENANT)).status_code == 404
    fa = client.get("/v1/forecast/S01/SKU001?horizon_days=7", headers=h(keys, "default")).json()
    fb = client.get("/v1/forecast/S01/SKU001?horizon_days=7", headers=h(keys, TENANT)).json()
    assert fa["run_id"] != fb["run_id"] and fa["daily"] != fb["daily"]


def _propose(client: TestClient, keys: Keys) -> dict[str, Any]:
    for sku in ("SKU001", "SKU002", "SKU003", "SKU004", "SKU005", "SKU006"):
        r = client.post("/v1/decisions/proposals", json={"store_id": "S01", "sku_id": sku},
                        headers=h(keys, "default"))
        if r.status_code == 201:
            body: dict[str, Any] = r.json()
            return body
    raise AssertionError("expected an order recommendation for some default-tenant SKU")


def test_rest_ledger_is_per_tenant_with_independent_chains(client: TestClient, keys: Keys) -> None:
    pid = _propose(client, keys)["id"]
    assert client.get(f"/v1/decisions/proposals/{pid}", headers=h(keys, "default")).status_code == 200
    # the other tenant: not found, not listed, not decidable
    assert client.get(f"/v1/decisions/proposals/{pid}", headers=h(keys, TENANT)).status_code == 404
    items = client.get("/v1/decisions/proposals", headers=h(keys, TENANT)).json()["items"]
    assert pid not in {p["id"] for p in items}
    assert client.post(f"/v1/decisions/proposals/{pid}/approve", json={}, headers=h(keys, TENANT, "approver")
                       ).status_code in (404, 409)
    assert client.get(f"/v1/decisions/proposals/{pid}", headers=h(keys, "default")).json()["status"] == "pending"
    va = client.get("/v1/decisions/audit/verify", headers=h(keys, "default")).json()
    vb = client.get("/v1/decisions/audit/verify", headers=h(keys, TENANT)).json()
    assert va["ok"] and vb["ok"] and va["entries"] >= 1 and vb["entries"] < va["entries"]


def test_decision_history_tool_reads_only_its_own_ledger(client: TestClient, keys: Keys, system: System,
                                                         acme: System) -> None:
    _propose(client, keys)
    a = execute(system.ctx, "decision_history", {}).output
    b = execute(acme.ctx, "decision_history", {}).output
    assert a["count"] >= 1
    assert {d["id"] for d in b["decisions"]}.isdisjoint({d["id"] for d in a["decisions"]})


# ------------------------------------------------------------------ memory + cache
def test_same_session_id_in_two_tenants_never_shares_memory(system: System, acme: System) -> None:
    sid = "shared-session-name"
    system.copilot.ask("Our target service level is 99%.", sid)
    a = system.copilot.ask("Should we reorder SKU002 at S01?", sid)
    b = acme.copilot.ask("Should we reorder SKU002 at S01?", sid)
    assert "0.99 service level" in a.answer
    assert "0.99 service level" not in b.answer and "0.95 service level" in b.answer
    assert acme.copilot.memory.prefs(sid) == {}
    assert [m["content"] for m in acme.copilot.memory.history(sid)] == [
        "Should we reorder SKU002 at S01?", b.answer]


def test_answer_cache_is_never_shared_across_tenants(system: System, acme: System) -> None:
    q = "What is the forecast for S01 SKU001 next week?"
    first = system.copilot.ask(q, "cache-a")
    again = system.copilot.ask(q, "cache-a2")
    assert first.status in ("ok", "cached") and again.status == "cached"
    other = acme.copilot.ask(q, "cache-b")
    assert other.status != "cached"
    assert other.data_version == acme.forecasts.data_version != first.data_version


def test_cache_scope_includes_the_tenant() -> None:
    from kairos.agent.graph import _scope

    assert _scope({}, "default") != _scope({}, TENANT)
    assert _scope({"service_level": "0.99"}, "default") != _scope({"service_level": "0.99"}, TENANT)


def test_rest_chat_is_answered_from_the_callers_tenant(client: TestClient, keys: Keys, acme: System) -> None:
    r = client.post("/v1/agent/chat", json={"message": "Forecast S01 SKU001 for next week", "session_id": "rest-s"},
                    headers=h(keys, TENANT))
    assert r.status_code == 200, r.text
    assert r.json()["data_version"] == acme.forecasts.data_version
    assert acme.copilot.memory.history("rest-s") != []


# ------------------------------------------------------------------ admin + quotas
def test_admin_routes_act_on_the_callers_tenant_only(client: TestClient, keys: Keys, system: System) -> None:
    before = system.forecasts.data_version
    r = client.post("/v1/admin/rollback", headers=h(keys, TENANT, "admin"))
    assert r.status_code in (200, 409), r.text  # 409 when acme has no earlier champion to restore
    assert system.forecasts.data_version == before
    assert client.post("/v1/admin/rollback", headers=h(keys, TENANT)).status_code == 403  # planner is not admin


def test_per_tenant_request_quota_is_enforced_and_isolated(system: System, acme: System, keys: Keys,
                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    from kairos.api.main import app

    monkeypatch.setattr(system.settings, "tenant_quotas", {TENANT: TenantQuota(rpm=3)})
    with TestClient(app) as c:
        codes = [c.get("/v1/model", headers=h(keys, TENANT)).status_code for _ in range(6)]
        assert codes[:3] == [200, 200, 200] and 429 in codes[3:]
        retry = c.get("/v1/model", headers=h(keys, TENANT)).headers.get("Retry-After")
        assert retry is not None and int(retry) >= 1
        # the other tenant is not throttled by acme's bucket
        assert all(c.get("/v1/model", headers=h(keys, "default")).status_code == 200 for _ in range(6))


def test_quota_defaults_and_overrides() -> None:
    s = Settings(env="test", tenant_rate_limit_per_min=50, tenant_llm_daily_budget_usd=2.0,
                 tenant_quotas={"big": TenantQuota(rpm=500, llm_daily_usd=20.0)})
    assert s.quota("small").rpm == 50 and s.quota("small").llm_daily_usd == 2.0
    assert s.quota("big").rpm == 500 and s.quota("big").llm_daily_usd == 20.0
    assert Settings(env="test").quota("x").rpm == 0  # 0 = no per-tenant cap


class _Costly:
    """Provider stub: every call costs a fixed amount."""

    def __init__(self, cost: float) -> None:
        self.cost, self.calls = cost, 0
        self._real = FakeLLM()

    def complete(self, **kw: Any) -> LLMResponse:
        self.calls += 1
        return dataclasses.replace(self._real.complete(**kw), cost_usd=self.cost)

    async def acomplete(self, **kw: Any) -> LLMResponse:
        return self.complete(**kw)


def _call(llm: Any) -> LLMResponse:
    resp: LLMResponse = llm.complete(tier="fast", system="s", messages=[{"role": "user", "content": "hi"}],
                                     tools=[])
    return resp


def test_tenant_llm_budget_stops_only_that_tenant_and_resets_daily() -> None:
    now = [1_000_000.0]
    provider = _Costly(0.6)
    a = TenantBudgetLLM(provider, "a", budget_usd=1.0, clock=lambda: now[0])
    b = TenantBudgetLLM(provider, "b", budget_usd=1.0, clock=lambda: now[0])
    _call(a)
    _call(a)  # spent 1.2 >= 1.0
    calls = provider.calls
    with pytest.raises(LLMUnavailable, match="tenant"):
        _call(a)
    assert provider.calls == calls  # the provider is not touched once the tenant is over budget
    _call(b)  # another tenant is unaffected
    assert a.status()["spent_usd"] == pytest.approx(1.2) and b.status()["spent_usd"] == pytest.approx(0.6)
    now[0] += 86_400
    _call(a)  # a new UTC day: the budget is back


def test_zero_budget_means_unlimited() -> None:
    llm = TenantBudgetLLM(_Costly(5.0), "a", budget_usd=0.0)
    for _ in range(3):
        _call(llm)


def test_tenant_systems_are_wrapped_with_the_tenant_budget(system: System, acme: System) -> None:
    assert isinstance(acme.copilot.llm, TenantBudgetLLM) or system.settings.quota(TENANT).llm_daily_usd == 0


def test_idempotency_scope_separates_credentials_and_bearer_tokens() -> None:
    from kairos.api.idempotency import credential_scope

    assert credential_scope("k1", None) != credential_scope("k2", None)
    assert credential_scope(None, "Bearer a") != credential_scope(None, "Bearer b")
    assert credential_scope(None, "Bearer a") != credential_scope(None, None)
    assert credential_scope("k1", None) == credential_scope("k1", None)
