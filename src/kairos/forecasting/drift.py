"""Drift-triggered retraining. A trigger only starts a normal train run; the gates decide.

K breaching checks in a row start one run, then a cooldown applies. State lives in the
artifact store, so it follows the tenant and the registry backend.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
from scipy.stats import ks_2samp

from kairos.config import Settings
from kairos.events import DomainEvent, bus
from kairos.forecasting.features import KEYS
from kairos.forecasting.registry import ArtifactStore
from kairos.observability import get_logger

log = get_logger(__name__)
STATE_KEY = "drift_state.json"


def ks_drift_share(sales: pd.DataFrame, recent_days: int = 28, reference_days: int = 182,
                   p_value: float = 0.01) -> float:
    """Share of series whose recent demand differs from its reference window (two-sample KS)."""
    clean = sales[~sales["stockout"].astype(bool)]
    recent_cut = sales["date"].max() - pd.Timedelta(days=recent_days)
    ref_cut = recent_cut - pd.Timedelta(days=reference_days)
    flags = []
    for _, g in clean.groupby(KEYS):
        ref = g.loc[(g["date"] > ref_cut) & (g["date"] <= recent_cut), "units_sold"]
        cur = g.loc[g["date"] > recent_cut, "units_sold"]
        if len(ref) >= 20 and len(cur) >= 7:
            flags.append(ks_2samp(ref, cur).pvalue < p_value)
    return float(sum(flags) / len(flags)) if flags else 0.0


def breaches(health: dict[str, Any], ks_share: float, accuracy: pd.DataFrame,
             settings: Settings) -> list[str]:
    """Why this check counts against the champion; empty when it does not."""
    reasons = []
    if health["status"] == "retrain_recommended":
        reasons.append(f"level shift in {health['series_level_shifted']} series")
    if ks_share >= settings.drift_ks_share and health["drifting_share"] >= settings.drift_ks_share:
        reasons.append(f"distribution drift (PSI and KS) in {ks_share:.0%} of series")
    if len(accuracy):
        weights = accuracy["observations"]
        actual = float((accuracy["actual"]).sum())
        bias = float((accuracy["bias"] * weights).sum() / weights.sum())
        mean_actual = actual / float(weights.sum())
        coverage = float((accuracy["coverage"] * weights).sum() / weights.sum())
        nominal = 1 - settings.interval_alpha
        if mean_actual > 0 and abs(bias) / mean_actual > settings.drift_bias_share:
            reasons.append(f"realised bias is {bias / mean_actual:+.0%} of demand")
        if nominal - coverage > settings.drift_coverage_gap:
            reasons.append(f"realised coverage {coverage:.0%} against {nominal:.0%} nominal")
    return reasons


def check(store: ArtifactStore, settings: Settings, reasons: list[str],
          retrain: Callable[[], Any], now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    state = json.loads(store.get(STATE_KEY)) if store.exists(STATE_KEY) else {}
    streak = state.get("streak", 0) + 1 if reasons else 0
    last = state.get("last_trigger")
    cooling = bool(
        last and now - datetime.fromisoformat(last) < timedelta(hours=settings.drift_cooldown_hours)
    )
    trigger = streak >= settings.drift_consecutive_checks and not cooling
    if trigger:
        log.warning("drift triggered retraining", fields={"reasons": reasons, "streak": streak})
        bus.publish(DomainEvent("drift.retrain_triggered", {"reasons": reasons}))
        state = {"streak": 0, "last_trigger": now.isoformat()}
    else:
        state = {"streak": streak, "last_trigger": last}
    # Saved before training: a run that crashes must still start the cooldown.
    store.put(STATE_KEY, json.dumps(state).encode())
    result: dict[str, Any] = {"reasons": reasons, "streak": streak, "cooling_down": cooling,
                              "triggered": trigger}
    if trigger:
        run = retrain()
        result.update(run_id=run.run_id, promoted=run.promoted)
    return result
