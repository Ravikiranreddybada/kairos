"""Explainable anomaly detection on daily sales.

Approach: robust residual scoring.

    baseline_t = rolling median (29d, centred) x weekday factor
    score_t    = (y_t - baseline_t) / (1.4826 * MAD of residuals)

Why not IsolationForest/autoencoders: planners must be told *why* a point is
flagged ("4.8 robust std above the weekday-adjusted baseline"), and robust
statistics give that for free, with no training and no drift. Known causes
(promotions, festivals, stockouts) are attributed instead of flagged, which
removes the false positives that make users ignore alerting systems.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from kairos.data.synthetic import festival_flag
from kairos.forecasting.features import KEYS


@dataclass(frozen=True)
class DetectorConfig:
    window: int = 29
    threshold: float = 5.0
    min_baseline: float = 2.0  # below this, series is too sparse for daily anomalies


def score(sales: pd.DataFrame, cfg: DetectorConfig | None = None) -> pd.DataFrame:
    cfg = cfg or DetectorConfig()
    parts = []
    for _, g in sales.sort_values("date").groupby(KEYS, sort=False):
        g = g.copy()
        y = g["units_sold"].astype(float)
        level = y.rolling(cfg.window, center=True, min_periods=cfg.window // 2).median()
        dow = g["date"].dt.dayofweek
        ratio = (y / level.replace(0, np.nan)).groupby(dow).transform("median").fillna(1.0)
        baseline = level * ratio
        resid = y - baseline
        mad = float(np.nanmedian(np.abs(resid - np.nanmedian(resid))))
        robust_sd = max(1.4826 * mad, 1.0)
        g["baseline"] = baseline
        g["score"] = resid / robust_sd
        parts.append(g)
    out = pd.concat(parts, ignore_index=True)
    out["festival"] = festival_flag(pd.DatetimeIndex(out["date"])) > 0.2
    return out


def recent_anomalies(sales: pd.DataFrame, threshold: float = 5.0) -> pd.DataFrame:
    if sales.empty:
        return pd.DataFrame()
    cutoff = sales["date"].max() - pd.Timedelta(days=180)
    return detect(sales[sales["date"] >= cutoff], DetectorConfig(threshold=threshold))


def detect(sales: pd.DataFrame, cfg: DetectorConfig | None = None) -> pd.DataFrame:
    cfg = cfg or DetectorConfig()
    s = score(sales, cfg)
    cand = s[(s["score"].abs() >= cfg.threshold) & (s["baseline"] >= cfg.min_baseline)].copy()
    cand["explained_by"] = np.select(
        [cand["stockout"], cand["on_promo"], cand["festival"]],
        ["stockout", "promotion", "festival"],
        default="",
    )
    cand["kind"] = np.where(cand["score"] > 0, "spike", "drop")
    cand["explanation"] = cand.apply(
        lambda r: (
            f"{r.units_sold:.0f} units vs expected {r.baseline:.1f} "
            f"({r.score:+.1f} robust std)"
            + (f"; likely due to {r.explained_by}" if r.explained_by else "; no known cause")
        ),
        axis=1,
    )
    cols = ["date", "store_id", "sku_id", "units_sold", "baseline", "score", "kind", "explained_by", "explanation"]
    return cand[cols].sort_values("score", key=np.abs, ascending=False).reset_index(drop=True)


def detect_joint(sales: pd.DataFrame, cfg: DetectorConfig | None = None) -> pd.DataFrame:
    """Robust joint anomaly score for demand, price, promotion and stock availability.

    Uses median/MAD-standardised features and a ridge-stabilised covariance,
    reporting the signed contributors instead of an opaque anomaly label.
    """
    cfg = cfg or DetectorConfig()
    rows: list[pd.DataFrame] = []
    for _, group in sales.sort_values("date").groupby(KEYS, sort=False):
        demand = score(group, cfg)
        frame = demand[["date", "store_id", "sku_id", "units_sold", "baseline"]].copy()
        price = group.get("unit_price", group.get("price", pd.Series(1.0, index=group.index))).astype(float).to_numpy()
        promo = group.get("on_promo", pd.Series(False, index=group.index)).astype(float).to_numpy()
        on_hand = group.get("on_hand_units", pd.Series(np.nan, index=group.index)).astype(float).to_numpy()
        features = pd.DataFrame({"demand": demand["score"].fillna(0).to_numpy(), "price": price, "promo": promo, "on_hand_ratio": on_hand / max(float(np.nanmedian(on_hand)) if np.isfinite(on_hand).any() else 1.0, 1.0)})
        center = features.median().fillna(0)
        scale = (features - center).abs().median().replace(0, 1).fillna(1) * 1.4826
        z = ((features - center) / scale).fillna(0)
        cov = np.cov(z.to_numpy(float), rowvar=False) + np.eye(len(z.columns)) * 0.05
        inv = np.linalg.pinv(cov)
        frame["joint_score"] = np.sqrt(np.einsum("ij,jk,ik->i", z.to_numpy(float), inv, z.to_numpy(float)))
        frame["contributors"] = [
            [{"variable": c, "z": round(float(r[c]), 2)} for c in z.columns[np.argsort(np.abs(r.to_numpy()))[::-1][:3]]]
            for _, r in z.iterrows()
        ]
        rows.append(frame)
    out = pd.concat(rows, ignore_index=True)
    out = out[out.joint_score >= cfg.threshold].copy()
    out["kind"] = "joint_shift"
    out["explanation"] = out.apply(lambda r: f"joint anomaly score {r.joint_score:.1f}; top contributors " + ", ".join(f"{x['variable']} {x['z']:+.1f}z" for x in r.contributors), axis=1)
    return out.sort_values("joint_score", ascending=False).reset_index(drop=True)


def evaluate(flags: pd.DataFrame, truth: pd.DataFrame) -> dict[str, float]:
    """Precision/recall of *unexplained* flags against injected ground truth."""
    f = flags[flags["explained_by"] == ""]
    key = ["date", "store_id", "sku_id"]
    f_keys = set(map(tuple, f[key].astype(str).to_numpy()))
    t_keys = set(map(tuple, truth[key].astype(str).to_numpy()))
    tp = len(f_keys & t_keys)
    precision = tp / len(f_keys) if f_keys else 0.0
    recall = tp / len(t_keys) if t_keys else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "flags": float(len(f_keys)), "truth": float(len(t_keys))}
