"""Read side of forecasting: serves published forecasts and what-if scenarios.

Training writes; this reads. Splitting them (CQRS-style) lets the API scale
horizontally with no model in memory except the small GBM used for what-if,
and lets training run as a separate job on its own schedule (ADR-0007).
"""

from __future__ import annotations

import dataclasses
import json
import threading
from dataclasses import dataclass
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd

from kairos.config import Settings
from kairos.data.warehouse import Warehouse
from kairos.forecasting.features import (
    KEYS,
    build_frame,
    feature_columns,
    future_frame,
    out_of_range,
)
from kairos.forecasting.models import LightGBMGlobal
from kairos.forecasting.monitor import assess
from kairos.forecasting.registry import Registry
from kairos.forecasting.segmentation import abc_xyz
from kairos.inventory.leadtime import LeadTime, estimate_lead_time
from kairos.inventory.network import NodeDemand, demand_correlation, pooling
from kairos.inventory.policy import (
    PolicyInput,
    allocate,
    decide,
    service_level_tradeoff,
    sigma_from_interval,
)
from kairos.inventory.settings import PlanningSettings, PolicySettingsStore
from kairos.inventory.simulate import SimInput, simulate
from kairos.observability import FEATURE_OUT_OF_RANGE, get_logger

# Feature -> plain-language driver, so a planner reads "promotion +38%", not "on_promo".
DRIVER_GROUPS = {
    "recent demand level": ("lag_", "roll_", "dow_mean_8w"),
    "weekly & yearly seasonality": ("dow", "dom", "month", "doy_"),
    "festival": ("festival",),
    "promotion": ("on_promo", "promo_ended_3d"),
    "price": ("price_ratio",),
    "store & product identity": ("store_id", "sku_id", "category"),
}


def _driver(feature: str) -> str:
    if feature == "dow_mean_8w":
        return "recent demand level"
    for name, prefixes in DRIVER_GROUPS.items():
        if any(feature == p or feature.startswith(p) for p in prefixes):
            return name
    return "other"


log = get_logger(__name__)


class NotReady(RuntimeError):
    """No champion model published yet."""


class NotFound(KeyError):
    pass


@dataclass
class _Loaded:
    run_id: str
    manifest: dict[str, Any]
    gbm: LightGBMGlobal | None
    gbm_unavailable: str | None = None  # why the GBM cannot serve (e.g. train/serve feature skew)


class ForecastService:
    def __init__(self, wh: Warehouse, settings: Settings, registry: Registry | None = None) -> None:
        self.wh = wh
        self.settings = settings
        self.policy_settings = PolicySettingsStore(settings)
        self.registry = registry or Registry(settings.registry_dir)
        self._loaded: _Loaded | None = None
        self._lock = threading.Lock()
        self._health_cache: dict[tuple[str, str, int], dict[str, Any]] = {}

    # -- model lifecycle -----------------------------------------------------
    def _current(self) -> _Loaded:
        champion = self.registry.champion()
        if champion is None:
            raise NotReady("no champion model; run `kairos train`")
        with self._lock:
            if self._loaded is None or self._loaded.run_id != champion:  # hot-reload on promotion
                manifest = self.registry.load_manifest(champion)
                gbm: LightGBMGlobal | None = None
                why: str | None = "champion has no gradient-boosting model"
                if self.registry.store.exists(f"runs/{champion}/lightgbm.txt"):
                    meta = json.loads(self.registry.read_file(champion, "lightgbm_meta.json"))
                    gbm = LightGBMGlobal(meta["horizon"], holiday_dates=tuple(meta.get("holiday_dates", ())))
                    gbm.booster = lgb.Booster(
                        model_str=self.registry.read_file(champion, "lightgbm.txt")
                    )
                    gbm.categories = meta["categories"]
                    gbm.features = meta.get("features") or gbm.booster.feature_name()
                    gbm.skus = self.wh.table("dim_sku")
                    # Train/serve skew: the model needs features this code version no longer builds.
                    missing = sorted(set(gbm.features) - set(feature_columns(gbm.horizon)))
                    why = None
                    if missing:
                        gbm, why = (
                            None,
                            (
                                f"champion {champion} was trained with features this version does "
                                f"not build ({missing}); retrain to restore what-if and explanations"
                            ),
                        )
                        log.warning("feature skew", fields={"run_id": champion, "missing": missing})
                self._loaded = _Loaded(champion, manifest, gbm, why)
            return self._loaded

    @property
    def data_version(self) -> str:
        return self.registry.champion() or "none"

    def model_card(self) -> dict[str, Any]:
        cur = self._current()
        m = cur.manifest
        return {
            "run_id": cur.run_id,
            "currency": self.settings.currency,
            "spec": m["spec"],
            "metrics": m["metrics"],
            "gates": m["gates"],
            "data": m["data"],
            "feature_importance": m.get("feature_importance", {}),
            "demand_patterns": m.get("demand_patterns", []),
            "significance_vs_champion": m.get("significance_vs_champion"),
            "gbm_unavailable": cur.gbm_unavailable,
        }

    # -- queries -------------------------------------------------------------
    def forecast(self, store_id: str, sku_id: str, horizon_days: int = 28) -> dict[str, Any]:
        self._current()
        horizon_days = max(1, min(horizon_days, self.settings.horizon_days))
        df = self.wh.query(
            "SELECT date, yhat, lo, hi, model, run_id FROM fact_forecast WHERE store_id = ? AND sku_id = ? "
            "ORDER BY date LIMIT ?",
            [store_id, sku_id, horizon_days],
        )
        if df.empty:
            raise NotFound(f"no forecast for {store_id}/{sku_id}")
        return self._forecast_response(store_id, sku_id, horizon_days, df)

    def forecasts_for_skus(self, store_id: str, skus: list[str], horizon_days: int) -> list[dict[str, Any]]:
        self._current()
        horizon_days = max(1, min(horizon_days, self.settings.horizon_days))
        rows = self.wh.query(
            "SELECT sku_id, date, yhat, lo, hi, model, run_id FROM ("
            "SELECT sku_id, date, yhat, lo, hi, model, run_id, "
            "row_number() OVER (PARTITION BY sku_id ORDER BY date) AS row_num "
            "FROM fact_forecast WHERE store_id = ? AND sku_id IN (SELECT unnest(CAST(? AS text[])))"
            ") AS ranked WHERE row_num <= ? "
            "ORDER BY sku_id, date",
            [store_id, skus, horizon_days],
        )
        return [
            self._forecast_response(store_id, str(sku_id), horizon_days, daily)
            for sku_id, daily in rows.groupby("sku_id", sort=False)
        ]

    def _forecast_response(
        self, store_id: str, sku_id: str, horizon_days: int, df: pd.DataFrame
    ) -> dict[str, Any]:
        return {
            "store_id": store_id,
            "sku_id": sku_id,
            "horizon_days": horizon_days,
            "total_units": round(float(df.yhat.sum()), 1),
            "total_bounds_method": "sum_of_daily_endpoints",
            "total_lo": round(float(df.lo.sum()), 1),
            "total_hi": round(float(df.hi.sum()), 1),
            "interval": f"{round(100 * (1 - self.settings.interval_alpha))}%",
            "model": str(df.model.iloc[0]),
            "run_id": str(df.run_id.iloc[0]),
            "daily": [
                {
                    "date": str(pd.Timestamp(r.date).date()),
                    "yhat": round(r.yhat, 2),
                    "lo": round(r.lo, 2),
                    "hi": round(r.hi, 2),
                }
                for r in df.itertuples()
            ],
        }

    def inventory_status(self, store_id: str, sku_id: str, include_cover: bool = False) -> dict[str, Any]:
        rows = self.wh.query(
            "SELECT as_of, on_hand_units, on_order_units FROM fact_inventory "
            "WHERE store_id = ? AND sku_id = ? ORDER BY as_of DESC LIMIT 1",
            [store_id, sku_id],
        )
        if rows.empty:
            raise NotFound(f"no inventory for {store_id}/{sku_id}")
        row = rows.iloc[0]
        result = {
            "store_id": store_id,
            "sku_id": sku_id,
            "as_of": str(pd.Timestamp(row.as_of).date()),
            "on_hand_units": int(row.on_hand_units),
            "on_order_units": int(row.on_order_units),
        }
        if include_cover:
            result["days_of_cover"] = self.inventory_policy(store_id, sku_id)["decision"]["days_of_cover"]
        return result

    def _classes(self) -> dict[tuple[str, str], str]:
        """ABC/XYZ class per series, recomputed when ingested data or the champion changes."""
        key = (self.wh.data_revision(), self.data_version)
        cached = getattr(self, "_class_cache", None)
        if cached is None or cached[0] != key:
            frame = abc_xyz(self.wh.sales())
            cached = (key, {(r.store_id, r.sku_id): r.abc + r.xyz for r in frame.itertuples()})
            self._class_cache = cached
        return cached[1]

    def _lead_time(self, supplier_id: str, master_mean: float, master_std: float) -> LeadTime:
        if not self.wh.has_table("fact_receipts"):
            return LeadTime(master_mean, master_std, "master_data")
        receipts = self.wh.query(
            "SELECT po_date, receipt_date FROM fact_receipts WHERE supplier_id = ?", [supplier_id]
        )
        return estimate_lead_time(
            receipts, master_mean, master_std, self.settings.lead_time_min_samples
        )

    def _policy_input(
        self,
        store_id: str,
        sku_id: str,
        service_level: float | None,
        lead_time_override: float | None,
        overrides: PlanningSettings | None = None,
    ) -> PolicyInput:
        rows = self._inventory_inputs(store_id, sku_id)
        if rows.empty:
            raise NotFound(f"unknown store/sku {store_id}/{sku_id}")
        if overrides is None:
            overrides = self.policy_settings.list(store_id).get((store_id, sku_id), PlanningSettings())
        daily = pd.DataFrame(self.forecast(store_id, sku_id, self.settings.horizon_days)["daily"])
        row = rows.iloc[0]
        lead = self._lead_time(str(row.supplier_id), float(row.lead_time_mean_days), float(row.lead_time_std_days))
        return self._policy_inputs_from_rows(
            store_id, sku_id, service_level, lead_time_override, overrides, row, daily,
            lead, self._classes().get((store_id, sku_id)),
        )

    def _inventory_inputs(self, store_id: str, sku_id: str | None = None) -> pd.DataFrame:
        sql = """
            SELECT k.sku_id, k.category, k.unit_cost, k.base_price, k.supplier_id, k.holding_cost_rate_annual,
                   s.lead_time_mean_days, s.lead_time_std_days, s.moq_units, i.on_hand_units, i.on_order_units
            FROM dim_sku k JOIN dim_supplier s USING (supplier_id)
            JOIN fact_inventory i ON i.sku_id = k.sku_id AND i.store_id = ?
        """
        return self.wh.query(sql + " WHERE k.sku_id = ?", [store_id, sku_id]) if sku_id else self.wh.query(sql, [store_id])

    def _policy_inputs_from_rows(
        self, store_id: str, sku_id: str, service_level: float | None, lead_time_override: float | None,
        overrides: PlanningSettings, r: Any, daily: pd.DataFrame, lead: LeadTime, cls: str | None,
    ) -> PolicyInput:
        L = float(lead_time_override or overrides.lead_time_days or lead.mean)
        source = "caller"
        if service_level is None and overrides.service_level is not None:
            service_level = overrides.service_level
            source = "planner_settings"
        if service_level is None:
            matrix = self.settings.service_level_matrix
            service_level = matrix.get(cls or "", 0.95)
            source = "abc_xyz_class" if cls in matrix else "default"
        window = daily.head(max(1, round(L)))
        as_of = pd.Timestamp(daily.date.iloc[0]) + pd.Timedelta(days=L - 1)
        expiry = overrides.expiry_date
        expiring = (min(float(r.on_hand_units), overrides.expiring_units or 0)
                    if expiry and pd.Timestamp(expiry) <= as_of else 0)
        d = float(window.yhat.mean())
        sig = sum(
            sigma_from_interval(lo, hi, self.settings.interval_alpha)
            for lo, hi in zip(window.lo, window.hi, strict=True)
        ) / len(window)
        return PolicyInput(
            store_id=store_id,
            sku_id=sku_id,
            daily_mean=d,
            daily_sigma=sig,
            lead_time_mean=L,
            lead_time_std=lead.std,
            on_hand=float(r.on_hand_units) - expiring,
            expiring_units=expiring,
            on_order=float(r.on_order_units),
            unit_cost=float(r.unit_cost),
            holding_rate_annual=float(r.holding_cost_rate_annual),
            moq=float(r.moq_units) if overrides.minimum_order is None else overrides.minimum_order,
            service_level=service_level,
            pack_size=overrides.pack_size or self.settings.sku_pack_sizes.get(sku_id, 1),
            capacity_units=(self.settings.store_capacity_units.get(store_id)
                            if overrides.capacity_units is None else overrides.capacity_units),
            unit_margin=max(float(r.base_price) - float(r.unit_cost), 0.0),
            abc_xyz=cls,
            service_level_source=source,
            lead_time_source=("override" if lead_time_override else
                              "planner_settings" if overrides.lead_time_days else lead.source),
        )

    def inventory_policy(
        self,
        store_id: str,
        sku_id: str,
        service_level: float | None = None,
        lead_time_override: float | None = None,
    ) -> dict[str, Any]:
        p = self._policy_input(store_id, sku_id, service_level, lead_time_override)
        return {
            "decision": decide(p).to_dict(),
            "policy_snapshot": dataclasses.asdict(p),
            "tradeoff": service_level_tradeoff(p),
            "inputs": {
                "daily_mean": round(p.daily_mean, 2),
                "daily_sigma": round(p.daily_sigma, 2),
                "lead_time_mean": p.lead_time_mean,
                "lead_time_std": p.lead_time_std,
                "lead_time_source": p.lead_time_source,
                "expiring_units": p.expiring_units,
                "abc_xyz": p.abc_xyz,
                "service_level_source": p.service_level_source,
            },
            "run_id": self.data_version,
        }

    def _check_ranges(self, cur: _Loaded, history: pd.DataFrame, future: pd.DataFrame) -> None:
        assert cur.gbm is not None and cur.gbm.skus is not None
        frame = build_frame(history, future, cur.gbm.skus, cur.gbm.horizon, cur.gbm.holiday_dates)
        self._record_out_of_range(cur, frame[frame["is_future"]])

    def _record_out_of_range(self, cur: _Loaded, served: pd.DataFrame) -> None:
        """Log and count, never block: an unusual value is information, not an error."""
        counts = out_of_range(served, cur.manifest.get("feature_ranges", {}))
        for feature, n in counts.items():
            FEATURE_OUT_OF_RANGE.labels(feature).inc(n)
        if counts:
            log.warning("features outside training range", fields={"features": counts})

    def what_if_promo(
        self, store_id: str, sku_id: str, start_date: str | None = None, days: int = 7
    ) -> dict[str, Any]:
        from kairos.forecasting.uplift import estimate_uplift

        forecast = self.forecast(store_id, sku_id, self.settings.horizon_days)
        series = self.wh.sales(store_id, sku_id)
        if series.empty:
            raise NotFound(f"unknown store/sku {store_id}/{sku_id}")
        daily = forecast["daily"]
        days = min(days, len(daily))
        first = pd.Timestamp(daily[0]["date"])
        latest = pd.Timestamp(daily[-days]["date"])
        requested = pd.Timestamp(start_date) if start_date else first
        start = min(max(requested, first), latest)
        offset = (start - first).days
        baseline = sum(row["yhat"] for row in daily[offset:offset + days])
        uplift = estimate_uplift(series)
        pct = uplift["promo_uplift_pct"]
        change = baseline * float(pct) / 100 if pct is not None else None
        return {
            "store_id": store_id,
            "sku_id": sku_id,
            "start_date": str(start.date()),
            "requested_start_date": str(requested.date()) if start_date else None,
            "days": days,
            "baseline_units": round(baseline, 1),
            "promo_units": round(baseline + change, 1) if change is not None else None,
            "uplift_pct": pct,
            "post_promo_dip_units": None,
            "net_incremental_units": None,
            "uplift_estimate": uplift,
            "run_id": forecast["run_id"],
        }

    def explain(self, store_id: str, sku_id: str, horizon_days: int = 28) -> dict[str, Any]:
        """Why is the forecast what it is? Per-driver effects from the GBM's exact SHAP values.

        LightGBM computes TreeSHAP natively (``pred_contrib=True``). With a
        Tweedie (log-link) model contributions are additive in log space, so each
        driver is reported as a multiplier on a baseline day:

            typical_day = baseline x prod(1 + effect_pct/100)      (exact)

        where ``typical_day`` is the geometric mean of the daily predictions.
        """
        cur = self._current()
        served = self.forecast(store_id, sku_id, horizon_days)
        name = served["model"]
        rec = cur.manifest.get("settings", {}).get("reconciliation_method")
        served_explanation = {
            "store_id": store_id, "sku_id": sku_id, "horizon_days": len(served["daily"]),
            "served_units_per_day": round(served["total_units"] / len(served["daily"]), 2),
            "served_model": name, "reconciliation_method": rec, "run_id": cur.run_id,
        }
        simple = {
            "ets": "ETS smooths historical demand, including level and seasonality where supported.",
            "croston_tsb": "Croston TSB estimates how often demand occurs and its size when it occurs.",
            "seasonal_naive": "Seasonal naive repeats recent comparable weekday demand.",
            "nhits": "N-HiTS learns demand patterns across multiple time scales from the sales history.",
            "tft": "Temporal Fusion Transformer learns a sequence forecast from the sales history.",
            "chronos": "Chronos uses a pretrained time-series model to forecast from the observed series.",
        }
        if name not in {"lightgbm", "lightgbm_tuned", "stacked", "ensemble"}:
            return {**served_explanation, "explained_model": name, "drivers": [],
                    "baseline_units_per_day": None, "model_units_per_day": None,
                    "note": simple.get(name, f"Served model: {name}.")}
        weights = cur.manifest.get("stack_weights", {}) if name == "stacked" else {}
        if name == "ensemble":
            weights = {"ets": 0.5, "lightgbm": 0.5}
        served_explanation["components"] = weights
        if cur.gbm is None or cur.gbm.booster is None or cur.gbm.skus is None:
            raise NotReady(f"explanation unavailable: {cur.gbm_unavailable}")
        hist = self.wh.sales(store_id, sku_id)
        if hist.empty:
            raise NotFound(f"unknown store/sku {store_id}/{sku_id}")
        H = cur.gbm.horizon
        frame = build_frame(hist, future_frame(hist, H), cur.gbm.skus, H, cur.gbm.holiday_dates)
        self._record_out_of_range(cur, frame[frame["is_future"]])
        fut = cur.gbm._align_categories(frame[frame["is_future"]].copy()).head(
            max(1, min(horizon_days, H))
        )
        cols = cur.gbm.features
        contrib = np.asarray(cur.gbm.booster.predict(fut[cols], pred_contrib=True))
        per_feature = pd.DataFrame(contrib[:, :-1], columns=cols).mean()
        bias = float(contrib[:, -1].mean())
        groups = per_feature.groupby(per_feature.index.map(_driver)).sum()
        drivers = [
            {"driver": g, "effect_pct": round(100 * (float(np.exp(v)) - 1), 2)}
            for g, v in groups.sort_values(key=np.abs, ascending=False).items()
        ]
        return {
            **served_explanation,
            "baseline_units_per_day": round(float(np.exp(bias)), 3),
            "model_units_per_day": round(float(np.exp(bias + per_feature.sum())), 3),
            "drivers": drivers,
            "explained_model": "lightgbm",
            "note": "Driver estimates describe the LightGBM component before hierarchy reconciliation.",
        }

    def reorder_worklist(
        self,
        store_id: str,
        service_level: float | None = None,
        top_k: int = 10,
        budget: float | None = None,
        offset: int = 0,
        view: str = "all",
        category: str | None = None,
    ) -> dict[str, Any]:
        """Every SKU at a store, ranked by stockout risk: the Monday-morning list."""
        self._current()
        daily = self.wh.query(
            "SELECT sku_id, date, yhat, lo, hi FROM fact_forecast WHERE store_id = ? ORDER BY sku_id, date", [store_id]
        )
        if daily.empty:
            raise NotFound(f"no forecasts for store {store_id}")
        daily = daily.round({"yhat": 2, "lo": 2, "hi": 2})
        rows = {row.sku_id: row for row in self._inventory_inputs(store_id).itertuples(index=False)}
        items: list[dict[str, Any]] = []
        lines: list[dict[str, float]] = []
        overrides = self.policy_settings.list(store_id)
        classes = self._classes()
        leads: dict[str, LeadTime] = {}
        for sku, forecast in daily.groupby("sku_id"):
            if sku not in rows:
                continue
            r = rows[sku]
            supplier = str(r.supplier_id)
            if supplier not in leads:
                leads[supplier] = self._lead_time(supplier, float(r.lead_time_mean_days), float(r.lead_time_std_days))
            p = self._policy_inputs_from_rows(
                store_id, str(sku), service_level, None, overrides.get((store_id, str(sku)), PlanningSettings()),
                r, forecast, leads[supplier], classes.get((store_id, str(sku))),
            )
            d = decide(p)
            lines.append(
                {
                    "cost": d.order_qty * p.unit_cost,
                    "benefit": d.stockout_probability * d.order_qty * p.unit_margin,
                }
            )
            items.append(
                {
                    "sku_id": sku,
                    "category": r.category,
                    "stockout_probability": round(d.stockout_probability, 3),
                    "should_order": d.should_order,
                    "order_qty": d.order_qty,
                    "inventory_position": round(d.inventory_position, 1),
                    "reorder_point": round(d.reorder_point, 1),
                    "days_of_cover": None if d.days_of_cover is None else round(d.days_of_cover, 1),
                    "service_level": d.service_level,
                    "abc_xyz": d.abc_xyz,
                    "lead_time_source": d.lead_time_source,
                    "constraints": list(d.constraints),
                    "order_value": round(lines[-1]["cost"], 2),
                }
            )
        if budget is not None:
            wanted = [i for i, item in enumerate(items) if item["order_qty"] > 0]
            funded = allocate([lines[i] for i in wanted], budget)
            for position, i in enumerate(wanted):
                if position not in funded:
                    items[i]["constraints"].append(
                        f"budget {budget:.0f} cut {items[i]['order_qty']:.0f} to 0"
                    )
                    items[i].update(order_qty=0.0, order_value=0.0)
        items.sort(key=lambda r: (-r["stockout_probability"], r["sku_id"]))
        cover = [r["days_of_cover"] for r in items if r["days_of_cover"] is not None]
        filtered = [
            r for r in items
            if (category is None or r["category"] == category)
            and (view != "order" or r["should_order"])
            and (view != "healthy" or not r["should_order"])
            and (view != "risk" or r["stockout_probability"] >= 0.5)
        ]
        top = filtered[offset:offset + top_k]
        return {
            "store_id": store_id,
            "service_level": service_level,
            "service_level_source": "caller" if service_level else "abc_xyz_class",
            "budget": budget,
            "budget_used": round(sum(i["order_value"] for i in items), 2),
            "currency": self.settings.currency,
            "skus_checked": len(items),
            "matched": len(filtered),
            "categories": sorted({str(r["category"]) for r in items}),
            "to_order": sum(r["should_order"] for r in top),
            "total_to_order": sum(r["should_order"] for r in items),
            "total_at_risk": sum(r["stockout_probability"] >= 0.5 for r in items),
            "mean_days_of_cover": round(sum(cover) / len(cover), 1) if cover else None,
            "items": top,
            "run_id": self.data_version,
        }

    def stress_test(
        self,
        store_id: str,
        sku_id: str,
        service_level: float | None = None,
        lead_time_delay_days: float = 0.0,
        demand_shock_pct: float = 0.0,
        n_paths: int | None = None,
    ) -> dict[str, Any]:
        """Monte-Carlo the current (s, S) policy, as-is and under a supply/demand disruption."""
        p = self._policy_input(store_id, sku_id, service_level, None)
        service_level = p.service_level
        dec = decide(p)
        fc = self.forecast(store_id, sku_id, self.settings.horizon_days)["daily"]
        mean = np.array([x["yhat"] for x in fc])
        sigma = np.array(
            [sigma_from_interval(x["lo"], x["hi"], self.settings.interval_alpha) for x in fc]
        )
        base = SimInput(
            daily_mean=mean,
            daily_sigma=sigma,
            on_hand=p.on_hand,
            on_order=p.on_order,
            lead_time_mean=p.lead_time_mean,
            lead_time_std=p.lead_time_std,
            reorder_point=dec.reorder_point,
            order_up_to=dec.reorder_point + p.daily_mean * p.review_days,
            moq=p.moq,
            service_level=service_level,
            review_days=p.review_days,
            n_paths=n_paths or self.settings.simulation_paths,
            seed=self.settings.seed,
        )
        baseline = simulate(base)
        disrupted = bool(lead_time_delay_days or demand_shock_pct)
        scenario = (
            simulate(
                dataclasses.replace(
                    base,
                    lead_time_delay_days=lead_time_delay_days,
                    demand_shock_pct=demand_shock_pct,
                )
            )
            if disrupted
            else baseline
        )
        # Distribution-free order-now: cover the scenario's service-level lead-time demand plus one review period.
        shocked_daily = p.daily_mean * (1 + demand_shock_pct / 100)
        target = scenario.quantile_reorder_point + shocked_daily * p.review_days
        gap = target - dec.inventory_position
        order_now = float(np.ceil(max(gap, p.moq))) if gap > 0 else 0.0
        return {
            "store_id": store_id,
            "sku_id": sku_id,
            "service_level": service_level,
            "scenario": {
                "lead_time_delay_days": lead_time_delay_days,
                "demand_shock_pct": demand_shock_pct,
            },
            "policy": {
                "reorder_point": round(dec.reorder_point, 1),
                "gaussian_safety_stock": round(dec.safety_stock, 1),
                "inventory_position": round(dec.inventory_position, 1),
            },
            "baseline": baseline.to_dict(),
            "disrupted": scenario.to_dict() if disrupted else None,
            "stockout_risk_change_pts": round(
                100 * (scenario.prob_stockout_in_horizon - baseline.prob_stockout_in_horizon), 1
            ),
            "distribution_free_reorder_point": round(scenario.quantile_reorder_point, 1),
            "recommended_order_now": order_now,
            "method": f"{base.n_paths} seeded Monte-Carlo paths, gamma-Poisson demand, gamma lead times, lost sales",
            "run_id": self.data_version,
        }

    def compare_reorder_cost(self, store_id: str, sku_id: str) -> dict[str, Any]:
        """Compare two reorder rules on the same demand and supplier scenarios."""
        p = self._policy_input(store_id, sku_id, None, None)
        forecast = self.forecast(store_id, sku_id, self.settings.horizon_days)
        observations = self.wh.sales(store_id, sku_id).tail(28)
        uncensored = observations.loc[~observations.stockout.astype(bool), "units_sold"]
        if uncensored.empty:
            raise NotReady("no uncensored sales in the last 28 observations")
        rate = float(uncensored.mean())
        decision = decide(p)
        naive_rop = rate * p.lead_time_mean
        daily = forecast["daily"]
        scenario = SimInput(
            daily_mean=np.array([row["yhat"] for row in daily]),
            daily_sigma=np.array([sigma_from_interval(row["lo"], row["hi"], self.settings.interval_alpha) for row in daily]),
            on_hand=p.on_hand, on_order=p.on_order, lead_time_mean=p.lead_time_mean, lead_time_std=p.lead_time_std,
            reorder_point=decision.reorder_point, order_up_to=decision.reorder_point + p.daily_mean * p.review_days,
            moq=p.moq, service_level=p.service_level, n_paths=self.settings.simulation_paths, seed=self.settings.seed,
            eoq=decision.eoq, pack_size=p.pack_size, capacity_units=p.capacity_units,
        )
        proposed = simulate(scenario)
        naive = simulate(dataclasses.replace(
            scenario, reorder_point=naive_rop, order_up_to=naive_rop + rate * p.review_days, eoq=0,
        ))

        def costs(result: Any) -> dict[str, float]:
            holding = result.expected_on_hand_unit_days * p.unit_cost * p.holding_rate_annual / 365
            shortage = result.expected_lost_units * p.unit_margin
            setup = result.expected_orders * p.order_cost
            return {"holding": round(holding, 2), "lost_margin": round(shortage, 2),
                    "ordering": round(setup, 2), "total": round(holding + shortage + setup, 2),
                    "fill_rate": round(result.fill_rate, 4)}

        base, kairos = costs(naive), costs(proposed)
        return {"baseline": base, "kairos": kairos, "expected_cost_difference": round(base["total"] - kairos["total"], 2),
                "horizon_days": len(daily), "paths": scenario.n_paths, "currency": self.settings.currency,
                "baseline_rule": "Mean uncensored sales over the last 28 observations, with no safety stock or EOQ",
                "run_id": forecast["run_id"]}

    def network_pooling(
        self, sku_id: str, service_level: float | None = None, dc_to_store_days: float | None = None
    ) -> dict[str, Any]:
        """Safety stock if every store buys direct vs a DC holding one pooled buffer."""
        stores = self.wh.query(
            "SELECT DISTINCT store_id FROM fact_forecast WHERE sku_id = ? ORDER BY 1", [sku_id]
        ).store_id.tolist()
        if len(stores) < 2:
            raise NotFound(f"pooling needs forecasts for {sku_id} at 2+ stores")
        inputs = [self._policy_input(s, sku_id, service_level, None) for s in stores]
        corr = demand_correlation(self.wh.sales(sku_id=sku_id), stores)
        first = inputs[0]
        # One buffer serves every store, so it is held to the most demanding of their targets.
        level = service_level or max(p.service_level for p in inputs)
        out = pooling(
            [NodeDemand(p.store_id, p.daily_mean, p.daily_sigma) for p in inputs],
            corr,
            max(p.lead_time_mean for p in inputs),
            max(p.lead_time_std for p in inputs),
            level,
            dc_to_store_days or self.settings.dc_to_store_days,
            first.unit_cost,
            first.holding_rate_annual,
            store_service_levels=[p.service_level for p in inputs],
            store_lead_times=[(p.lead_time_mean, p.lead_time_std) for p in inputs],
        )
        return {"sku_id": sku_id, **out, "run_id": self.data_version}

    def model_health(self, top_k: int = 5) -> dict[str, Any]:
        cur = self._current()
        key = (cur.run_id, self.wh.data_revision(), top_k)
        cached = self._health_cache.get(key)
        if cached is not None:
            return cached
        fc = self.wh.query("SELECT store_id, sku_id, yhat FROM fact_forecast")
        result = assess(self.wh.sales(), fc, {**cur.manifest, "run_id": cur.run_id}, top_k=top_k)
        self._health_cache = {key: result}
        return result

    def stores_skus(self) -> pd.DataFrame:
        return self.wh.query("SELECT DISTINCT store_id, sku_id FROM fact_forecast ORDER BY 1, 2")[
            KEYS
        ]
