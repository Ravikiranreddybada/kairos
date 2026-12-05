"""Transparent promotion uplift estimator with stated observational assumptions."""
from __future__ import annotations

import numpy as np
import pandas as pd


def estimate_uplift(sales: pd.DataFrame) -> dict[str, float | str | None]:
    """OLS log-demand elasticity with weekday and series controls and robust CI."""
    import statsmodels.formula.api as smf

    data = sales.copy()
    price = data.get("unit_price", data.get("price"))
    if price is None or "on_promo" not in data or len(data) < 30:
        return {"method": "unavailable", "elasticity": None, "ci_low": None, "ci_high": None,
                "promo_uplift_pct": None, "uncertainty": "insufficient price/promotion history"}
    data["log_y"] = np.log1p(data["units_sold"].astype(float).where(~data["stockout"].astype(bool)))
    data["log_price"] = np.log(np.maximum(price.astype(float), 1e-6))
    data["dow"] = data["date"].dt.dayofweek
    data["series"] = data["store_id"].astype(str) + "|" + data["sku_id"].astype(str)
    fit = smf.ols("log_y ~ log_price + on_promo + C(dow) + C(series)", data=data.dropna()).fit(cov_type="HC3")
    coef, ci = fit.params.get("log_price"), fit.conf_int().loc["log_price"]
    promo = fit.params.get("on_promo", 0.0)
    return {"method": "log_log_ols_hc3", "elasticity": round(float(coef), 4), "ci_low": round(float(ci.iloc[0]), 4), "ci_high": round(float(ci.iloc[1]), 4), "promo_uplift_pct": round(100 * (np.exp(promo) - 1), 1), "uncertainty": "95% HC3 confidence interval; observational estimate conditional on measured controls"}
