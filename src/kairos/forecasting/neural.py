"""Lazy NeuralForecast adapters; importing this module never imports torch."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from kairos.forecasting.models import OUT_COLS


class NeuralForecastCandidate:
    """N-HiTS/TFT adapter, enabled only when the optional neural extra is installed."""

    def __init__(self, kind: str, horizon: int, seed: int = 7) -> None:
        self.name, self.kind, self.horizon, self.seed = kind.lower(), kind, horizon, seed
        self._model: Any = None

    def fit(self, history: pd.DataFrame, skus: pd.DataFrame) -> NeuralForecastCandidate:
        from neuralforecast import (
            NeuralForecast,  # optional: imports torch only on enabled training
        )
        from neuralforecast.models import NHITS, TFT

        model_cls = NHITS if self.kind == "NHITS" else TFT
        frame = history.copy()
        frame["unique_id"] = frame["store_id"].astype(str) + "|" + frame["sku_id"].astype(str)
        frame = frame.loc[~frame["stockout"].astype(bool), ["unique_id", "date", "units_sold"]]
        frame.columns = ["unique_id", "ds", "y"]
        self._model = NeuralForecast(
            models=[
                model_cls(
                    h=self.horizon,
                    input_size=min(90, len(frame) // max(frame.unique_id.nunique(), 1)),
                    random_seed=self.seed,
                )
            ],
            freq="D",
        )
        self._model.fit(frame)
        return self

    def predict(self, history: pd.DataFrame, future: pd.DataFrame) -> pd.DataFrame:
        if self._model is None:
            raise RuntimeError("fit() first")
        frame = future.copy()
        frame["unique_id"] = frame["store_id"].astype(str) + "|" + frame["sku_id"].astype(str)
        raw = self._model.predict().rename(columns={self.kind: "yhat", "ds": "date"})
        out = frame.merge(raw[["unique_id", "date", "yhat"]], on=["unique_id", "date"], how="left")
        out["yhat"] = np.clip(out["yhat"].fillna(0.0), 0, None)
        return out[OUT_COLS]
