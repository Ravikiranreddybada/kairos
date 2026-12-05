"""Hierarchical forecast reconciliation.

Planners look at total -> store -> store x SKU. Independently forecast
levels do not add up, which destroys trust ("the store number doesn't match
the sum of its SKUs"). Reconciliation projects base forecasts onto the
coherent subspace:

    y_tilde = S (S' W^-1 S)^-1 S' W^-1 y_hat

``S`` is the summing matrix. ``W`` choices:
* identity        -> OLS
* diag(S @ 1)     -> WLS-structural (weights by number of children; robust default)
* shrunk covariance -> MinT shrinkage (uses backtest residuals when available)

Bottom-up is the special case that ignores upper-level information.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd


def summing_matrix(bottom: list[tuple[str, str]]) -> tuple[np.ndarray, list[str]]:
    """Rows: total, each store, each (store, sku). Columns: bottom series."""
    stores = sorted({s for s, _ in bottom})
    labels = ["total", *[f"store:{s}" for s in stores], *[f"{s}|{k}" for s, k in bottom]]
    n_b = len(bottom)
    rows = [np.ones(n_b)]
    for s in stores:
        rows.append(np.array([1.0 if b[0] == s else 0.0 for b in bottom]))
    rows.extend(np.eye(n_b))
    return np.vstack(rows), labels


Method = Literal["ols", "wls_struct", "bottom_up", "mint_shrink"]


def shrink_covariance(residuals: np.ndarray) -> np.ndarray:
    """Schäfer--Strimmer-style shrinkage to a scaled diagonal target.

    The finite-sample shrinkage intensity is estimated from fourth moments and
    clipped to a valid range.  A small ridge makes the projection robust when
    histories are short or residuals are collinear.
    """
    x = np.asarray(residuals, dtype=float)
    x = x[:, np.all(np.isfinite(x), axis=0)]
    if x.shape[1] < 2:
        return np.eye(x.shape[0])
    x = x - x.mean(axis=1, keepdims=True)
    sample = x @ x.T / x.shape[1]
    target = np.diag(np.diag(sample))
    phi = ((x[:, None, :] * x[None, :, :] - sample[:, :, None]) ** 2).mean(axis=2).sum()
    gamma = float(((sample - target) ** 2).sum())
    intensity = 1.0 if gamma <= 1e-12 else float(np.clip(phi / x.shape[1] / gamma, 0, 1))
    cov = intensity * target + (1 - intensity) * sample
    return cov + np.eye(cov.shape[0]) * max(float(np.trace(cov)) / max(cov.shape[0], 1), 1.0) * 1e-8


def reconcile(base: np.ndarray, S: np.ndarray, method: Method = "wls_struct", residuals: np.ndarray | None = None) -> np.ndarray:
    """``base``: (n_nodes, H) base forecasts for every node. Returns coherent (n_nodes, H)."""
    n_b = S.shape[1]
    if method == "bottom_up":
        return S @ base[-n_b:]
    if method == "mint_shrink":
        if residuals is None:
            raise ValueError("mint_shrink requires backtest residuals")
        W = shrink_covariance(residuals)
        winv = np.linalg.pinv(W)
    else:
        w = np.ones(S.shape[0]) if method == "ols" else S.sum(axis=1)
        winv = np.diag(1.0 / w)
    P = np.linalg.solve(S.T @ winv @ S, S.T @ winv)  # (n_b, n_nodes)
    # Rebuild all levels from clipped bottoms: forecasts remain non-negative
    # without sacrificing the algebraic coherence MinT promises.
    return S @ np.clip(P @ base, 0, None)


def reconcile_frame(
    bottom_fc: pd.DataFrame, upper_fc: pd.DataFrame, method: Method = "wls_struct",
    residuals: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Reconcile long-format forecasts.

    ``bottom_fc``: date, store_id, sku_id, yhat. ``upper_fc``: date, node, yhat
    with node in {"total", "store:<id>"}. Returns date, node, yhat for all nodes.
    """
    wide_b = bottom_fc.pivot_table(index=["store_id", "sku_id"], columns="date", values="yhat")
    bottom = [(str(s), str(k)) for s, k in wide_b.index]
    S, labels = summing_matrix(bottom)
    wide_u = upper_fc.pivot_table(index="node", columns="date", values="yhat").reindex(columns=wide_b.columns)
    n_upper = S.shape[0] - len(bottom)
    upper_labels = labels[:n_upper]
    if method != "bottom_up" and set(upper_labels) - set(wide_u.index):
        raise ValueError("upper forecasts missing nodes; use bottom_up")
    upper = wide_u.reindex(upper_labels).to_numpy() if method != "bottom_up" else np.zeros((n_upper, wide_b.shape[1]))
    base = np.vstack([upper, wide_b.to_numpy()])
    residual_matrix = None
    if residuals is not None:
        wide_r = residuals.pivot_table(index=["store_id", "sku_id"], columns="date", values="residual")
        bottom_r = wide_r.reindex(wide_b.index).dropna(axis=1).to_numpy()
        residual_matrix = np.vstack([S[:n_upper] @ bottom_r, bottom_r])
    coherent = reconcile(base, S, method, residual_matrix)
    out = pd.DataFrame(coherent, index=labels, columns=wide_b.columns)
    long = out.reset_index(names="node").melt(id_vars="node", var_name="date", value_name="yhat")
    long["date"] = pd.to_datetime(long["date"])
    return long
