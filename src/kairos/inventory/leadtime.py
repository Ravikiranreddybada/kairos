"""Supplier lead time estimated from purchase-order receipts, with a master-data fallback."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import pandas as pd
from scipy.stats import t


@dataclass(frozen=True)
class LeadTime:
    mean: float
    std: float
    source: Literal["estimated", "master_data", "override"]
    samples: int = 0
    mean_low: float | None = None  # 95% bounds of the mean
    mean_high: float | None = None
    gamma_shape: float | None = None
    gamma_scale: float | None = None


def estimate_lead_time(
    receipts: pd.DataFrame, master_mean: float, master_std: float, min_samples: int = 8
) -> LeadTime:
    """``receipts`` holds one supplier's ``po_date`` and ``receipt_date``."""
    days = (pd.to_datetime(receipts["receipt_date"]) - pd.to_datetime(receipts["po_date"])).dt.days
    days = days[days >= 0].astype(float)
    n = len(days)
    if n < max(min_samples, 2) or float(days.mean()) <= 0:
        return LeadTime(master_mean, master_std, "master_data", n)
    mean, std = float(days.mean()), float(days.std(ddof=1))
    half = float(t.ppf(0.975, n - 1)) * std / math.sqrt(n)
    shape = (mean / std) ** 2 if std > 0 else None
    scale = std**2 / mean if std > 0 else None
    return LeadTime(mean, std, "estimated", n, max(mean - half, 0.0), mean + half, shape, scale)
