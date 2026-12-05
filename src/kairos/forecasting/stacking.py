"""Leakage-safe forecast stacking fitted only on out-of-fold predictions."""
from __future__ import annotations

import numpy as np
import pandas as pd


def stacked_predictions(predictions: dict[str, pd.DataFrame], columns: list[str]) -> pd.DataFrame | None:
    """Return a non-negative, sum-to-one OOF blend, or ``None`` when unavailable.

    The weights are fitted on the supplied inner/OOF folds, never on refit data.
    """
    if len(predictions) < 2:
        return None
    names = sorted(predictions)
    keys = columns[:-1]
    joined = predictions[names[0]][columns].rename(columns={"yhat": names[0]})
    for name in names[1:]:
        joined = joined.merge(predictions[name][[*keys, "yhat"]].rename(columns={"yhat": name}), on=keys)
    usable = joined.dropna(subset=["y", *names])
    if usable.empty:
        return None
    x, y = usable[names].to_numpy(float), usable["y"].to_numpy(float)
    # Projected least-squares: simple, deterministic and dependency-free.
    weights = np.linalg.lstsq(x, y, rcond=None)[0]
    weights = np.clip(weights, 0, None)
    weights = weights / weights.sum() if weights.sum() else np.repeat(1 / len(names), len(names))
    out = joined[keys].copy()
    out["yhat"] = joined[names].to_numpy(float) @ weights
    out.attrs["weights"] = dict(zip(names, map(float, weights), strict=True))
    return out


def apply_stacking(predictions: dict[str, pd.DataFrame], columns: list[str], weights: dict[str, float]) -> pd.DataFrame:
    """Apply OOF-learned weights to a refit forecast without re-estimating them."""
    keys = columns[:-1]
    out = predictions[next(iter(weights))][keys].copy()
    out["yhat"] = sum(float(weights[name]) * predictions[name]["yhat"].to_numpy(float) for name in weights)
    return out
