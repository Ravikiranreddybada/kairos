"""Leakage-safe, budgeted LightGBM tuning.

The search window ends before the first outer (promotion-gate) fold.  Optuna
therefore never sees an observation that is used to choose or score the
challenger in the gates.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from kairos.forecasting.backtest import backtest
from kairos.forecasting.metrics import summarize
from kairos.forecasting.models import LightGBMGlobal


def tune_lightgbm(
    sales: pd.DataFrame,
    skus: pd.DataFrame,
    horizon: int,
    gate_folds: int,
    trials: int,
    seed: int,
    holidays: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Return best GBM parameters from folds strictly before outer gate folds."""
    try:
        import optuna
    except ImportError as exc:  # optional extra keeps the ordinary offline install small
        raise RuntimeError("tuning requires `pip install -e '.[tune]'`") from exc

    first_gate_cutoff = sales["date"].max() - pd.Timedelta(days=horizon * gate_folds)
    inner_sales = sales[sales["date"] <= first_gate_cutoff].copy()
    if inner_sales["date"].nunique() < horizon * 3:
        raise ValueError("not enough history for tuning folds before promotion-gate folds")
    # Two folds give a walk-forward mean while retaining an entirely disjoint outer test window.
    inner_folds = min(2, max(1, inner_sales["date"].nunique() // horizon - 1))

    def objective(trial: Any) -> float:
        params = {
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.12, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 15, 63),
            "min_data_in_leaf": trial.suggest_int("min_data_in_leaf", 20, 100),
            "feature_fraction": trial.suggest_float("feature_fraction", 0.6, 1.0),
            "bagging_fraction": trial.suggest_float("bagging_fraction", 0.6, 1.0),
            "lambda_l2": trial.suggest_float("lambda_l2", 0.01, 10.0, log=True),
        }
        oof = backtest(LightGBMGlobal(horizon, seed=seed, holiday_dates=holidays, **params), inner_sales, skus, horizon, inner_folds)
        return float(summarize(oof, None)["wape"])

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=seed))
    study.optimize(objective, n_trials=trials, show_progress_bar=False)
    return {"params": study.best_params, "best_wape": study.best_value, "trials": trials, "inner_folds": inner_folds,
            "inner_end": str(first_gate_cutoff.date())}
