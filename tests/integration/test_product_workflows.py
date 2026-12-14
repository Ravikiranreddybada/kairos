"""Regression coverage for trust issues and normal product entry points."""
from pathlib import Path

import pytest

from kairos.inventory.settings import PlanningSettings, PolicySettingsStore


def test_copilot_uses_inventory_and_scoped_sales(system):
    stock = system.copilot.ask("How many units of SKU002 are on hand at S01?", "audit-stock")
    expected = system.wh.query(
        "SELECT on_hand_units FROM fact_inventory WHERE store_id='S01' AND sku_id='SKU002'"
    ).iloc[0, 0]
    assert [call["name"] for call in stock.tool_calls] == ["inventory_status"]
    assert f"{expected} units on hand" in stock.answer
    decisions = system.copilot.ask("What did we order before for SKU002 at S01?", "audit-history")
    assert [call["name"] for call in decisions.tool_calls] == ["decision_history"]
    sales = system.copilot.ask("How many units did we sell in 2025?", "audit-year")
    total = system.wh.query(
        "SELECT SUM(units_sold) FROM fact_sales WHERE date BETWEEN '2025-01-01' AND '2025-12-31'"
    ).iloc[0, 0]
    assert [call["name"] for call in sales.tool_calls] == ["sales_totals"]
    assert str(int(total)) in sales.answer
    grouped = system.copilot.ask("Which category sold the most last month?", "audit-category")
    assert grouped.tool_calls[0]["input"]["group_by"] == "category"
    assert grouped.tool_calls[0]["input"]["period"] == "last_month"
    assert grouped.grounding["passed"]


def test_follow_up_switches_store_and_chat_refuses_writes(system):
    result = system.copilot.ask("Should we reorder SKU002 at S01?", "followup-store")
    assert result.grounding["passed"]
    next_turn = system.copilot.ask("What about S02?", "followup-store")
    assert next_turn.tool_calls[0]["input"]["store_id"] == "S02"
    assert next_turn.tool_calls[0]["input"]["sku_id"] == "SKU002"
    write = system.copilot.ask("Create a purchase order for SKU002 at S01", "draft-refusal")
    assert not write.tool_calls
    assert "read-only" in write.answer


def test_policy_settings_survive_a_new_store_instance(settings, tmp_path: Path):
    scoped = settings.model_copy(update={"data_dir": tmp_path})
    store = PolicySettingsStore(scoped)
    overrides = PlanningSettings(lead_time_days=7, minimum_order=20, capacity_units=550,
                                 pack_size=12, service_level=.97)
    store.save("S01", "SKU002", overrides)
    assert PolicySettingsStore(scoped).list("S01") == {("S01", "SKU002"): overrides}
    assert not PolicySettingsStore(scoped.for_tenant("another")).list("S01")
    with pytest.raises(ValueError, match="expiry date"):
        PlanningSettings(expiring_units=20)


def test_forecast_total_and_network_safety_stock_match_their_labels(system):
    p = system.forecasts.inventory_policy("S01", "SKU002")["decision"]
    network = system.forecasts.network_pooling("SKU002")
    first = next(row for row in network["stores"] if row["store_id"] == "S01")
    assert first["store_direct_ss"] == pytest.approx(p["safety_stock"])
    forecast = system.forecasts.forecast("S01", "SKU002")
    assert forecast["total_bounds_method"] == "sum_of_daily_endpoints"
    answer = system.copilot.ask("What is the forecast for SKU002 at S01 next 7 days?", "audit-interval")
    assert "80% interval" not in answer.answer


def test_inventory_followup_keeps_the_measure_and_series(system):
    sid = "stock-followup"
    system.copilot.ask("How many units of SKU002 are on hand at S01?", sid)
    switched_store = system.copilot.ask("What about S02?", sid)
    assert switched_store.tool_calls[0]["name"] == "inventory_status"
    assert switched_store.tool_calls[0]["input"]["store_id"] == "S02"
    switched_sku = system.copilot.ask("And SKU003?", sid)
    assert switched_sku.tool_calls[0]["name"] == "inventory_status"
    assert switched_sku.tool_calls[0]["input"]["store_id"] == "S02"
    assert switched_sku.tool_calls[0]["input"]["sku_id"] == "SKU003"


def test_imported_identifiers_are_valid_and_keep_offline_tool_scope():
    import pandas as pd

    from kairos.data.contracts import validate_table
    from kairos.llm.cache import entities
    from kairos.llm.client import FakeLLM

    sales = pd.DataFrame([{
        "date": "2026-01-01", "store_id": "north1", "sku_id": "drink-7", "units_sold": 8,
        "price": 5.0, "on_promo": False, "stockout": False,
    }])
    approved = validate_table("fact_sales", sales)
    assert approved.good.iloc[0].store_id == "NORTH1"
    assert approved.good.iloc[0].sku_id == "DRINK-7"
    assert validate_table("fact_sales", sales.assign(store_id="North 1")).good.empty

    question = "How many units of SKU: DRINK-7 are on hand at store: NORTH1?"
    llm = FakeLLM()
    first = llm.plan(question)
    assert first[0].name == "inventory_status"
    assert first[0].input == {"store_id": "NORTH1", "sku_id": "DRINK-7", "include_cover": False}
    followup = llm.plan("What about store: NORTH2?", [question])
    assert followup[0].name == "inventory_status"
    assert followup[0].input["store_id"] == "NORTH2"
    assert entities(question) != entities(question.replace("NORTH1", "SOUTH1"))
