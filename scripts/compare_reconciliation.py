"""Compare WLS and MinT on later folds using residuals from earlier folds only."""
from __future__ import annotations

import json

import pandas as pd

from kairos.bootstrap import build_warehouse
from kairos.config import get_settings
from kairos.forecasting.backtest import backtest, make_folds
from kairos.forecasting.conformal import series_scales
from kairos.forecasting.features import KEYS
from kairos.forecasting.metrics import summarize
from kairos.forecasting.pipeline import _models, _upper_level_forecasts, compose
from kairos.forecasting.reconcile import Method, reconcile_frame
from kairos.forecasting.registry import Registry
from kairos.forecasting.segmentation import classify_demand, model_segment


def main() -> None:
    settings = get_settings()
    warehouse = build_warehouse(settings)
    registry = Registry(settings.registry_dir)
    champion = registry.champion()
    if champion is None:
        raise SystemExit("Train a local champion first.")
    manifest = registry.load_manifest(champion)
    spec = {segment: manifest["spec"][segment] for segment in ("regular", "intermittent")}
    models = _models(settings)
    if not set(spec.values()) <= set(models):
        raise SystemExit("This benchmark expects a baseline champion with individual models.")
    sales, skus = warehouse.sales(), warehouse.table("dim_sku")
    horizon = settings.horizon_days
    folds = make_folds(sales.date.max(), horizon, settings.backtest_folds)
    if len(folds) < 2:
        raise SystemExit("Use at least two folds.")
    first_history = sales[sales.date <= folds[0].cutoff]
    segments = {(r.store_id, r.sku_id): model_segment(r.pattern)
                for r in classify_demand(first_history).itertuples()}
    predictions = {
        name: backtest(models[name], sales, skus, horizon, len(folds))
        for name in set(spec.values())
    }
    combined = compose(predictions, spec, segments)
    methods: tuple[Method, ...] = ("wls_struct", "mint_shrink")
    results: dict[Method, list[pd.DataFrame]] = {method: [] for method in methods}
    for fold in folds[1:]:
        earlier = combined[(combined.date <= fold.cutoff) & ~combined.stockout].copy()
        earlier["residual"] = earlier.y - earlier.yhat
        actual = combined[combined.fold == fold.index]
        upper = _upper_level_forecasts(sales[sales.date <= fold.cutoff], horizon)
        for method in methods:
            reconciled = reconcile_frame(
                actual[["date", *KEYS, "yhat"]], upper, method=method,
                residuals=earlier[["date", *KEYS, "residual"]],
            )
            bottom = reconciled[reconciled.node.str.contains("|", regex=False)].copy()
            bottom[KEYS] = bottom.node.str.split("|", expand=True)
            results[method].append(actual.drop(columns="yhat").merge(bottom[["date", *KEYS, "yhat"]]))
    print(json.dumps({
        "champion": champion, "folds": [fold.index for fold in folds[1:]],
        "methods": {method: summarize(pd.concat(frames), series_scales(first_history))
                    for method, frames in results.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
