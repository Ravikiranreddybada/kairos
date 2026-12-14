"""Estimate the association of promotion and price with uncensored sales."""
from __future__ import annotations

import numpy as np
import pandas as pd


def estimate_uplift(sales: pd.DataFrame, price_ratio: float = 0.85) -> dict[str, float | str | None]:
    """Return one estimate for the joint promotion and discount scenario."""
    import statsmodels.formula.api as smf

    unavailable: dict[str, float | str | None] = {
        "method": "unavailable", "elasticity": None, "ci_low": None, "ci_high": None,
        "promo_uplift_pct": None, "promo_ci_low_pct": None, "promo_ci_high_pct": None,
        "uncertainty": "insufficient uncensored price and promotion history",
    }
    data = sales.loc[~sales["stockout"].astype(bool)].copy()
    price = data.get("unit_price", data.get("price"))
    if price is None or "on_promo" not in data or len(data) < 30:
        return unavailable
    data = data.loc[price.gt(0)].copy()
    data["promo"] = data["on_promo"].astype(int)
    if data.groupby("promo").size().reindex([0, 1], fill_value=0).min() < 5:
        return unavailable
    data["log_y"] = np.log1p(data["units_sold"].astype(float))
    data["log_price"] = np.log(price.loc[data.index].astype(float))
    data["dow"] = data["date"].dt.dayofweek
    data["series"] = data["store_id"].astype(str) + "|" + data["sku_id"].astype(str)
    fit = smf.ols("log_y ~ log_price + promo + C(dow) + C(series)", data=data).fit(cov_type="HC3")
    contrast = np.array([{"promo": 1.0, "log_price": np.log(price_ratio)}.get(name, 0.0) for name in fit.params.index])
    # If price and promotion always move together, only estimable contrasts can be reported.
    design = fit.model.exog
    if not np.allclose(contrast @ np.linalg.pinv(design) @ design, contrast):
        return unavailable
    test = fit.t_test(contrast)
    point = float(np.ravel(test.effect)[0])
    low, high = test.conf_int()[0]
    if not np.isfinite([point, low, high]).all() or high > 50:
        return unavailable
    price_ci = fit.conf_int().loc["log_price"]
    return {
        "method": "log1p_ols_hc3", "elasticity": round(float(fit.params["log_price"]), 4),
        "ci_low": round(float(price_ci.iloc[0]), 4), "ci_high": round(float(price_ci.iloc[1]), 4),
        "promo_uplift_pct": round(float(100 * np.expm1(point)), 1),
        "promo_ci_low_pct": round(float(100 * np.expm1(low)), 1),
        "promo_ci_high_pct": round(float(100 * np.expm1(high)), 1),
        "uncertainty": "95% confidence interval for the historical association, adjusted for weekday and price",
    }
