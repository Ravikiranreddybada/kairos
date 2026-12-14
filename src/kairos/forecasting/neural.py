"""Lazy NeuralForecast adapters; importing this module never imports torch."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from kairos.forecasting.models import OUT_COLS


class NeuralForecastCandidate:
    """N-HiTS/TFT adapter, enabled only when the optional neural extra is installed."""

    def __init__(self, kind: str, horizon: int, seed: int = 7) -> None:
        self.name, self.kind, self.horizon, self.seed = kind.lower(), kind.upper(), horizon, seed
        self._model: Any = None

    def fit(self, history: pd.DataFrame, skus: pd.DataFrame) -> NeuralForecastCandidate:
        from neuralforecast import (
            NeuralForecast,  # optional: imports torch only on enabled training
        )
        from neuralforecast.models import NHITS, TFT

        model_cls = NHITS if self.kind == "NHITS" else TFT
        options = {"hidden_size": 32} if self.kind == "TFT" else {}
        frame = history.copy()
        frame["unique_id"] = frame["store_id"].astype(str) + "|" + frame["sku_id"].astype(str)
        frame["available_mask"] = (~frame["stockout"].astype(bool)).astype(float)
        frame["y"] = frame["units_sold"].where(frame["available_mask"].astype(bool), 0)
        frame = frame[["unique_id", "date", "y", "available_mask"]].rename(columns={"date": "ds"})
        self._model = NeuralForecast(
            models=[
                model_cls(
                    h=self.horizon,
                    input_size=min(90, len(frame) // max(frame.unique_id.nunique(), 1)),
                    random_seed=self.seed,
                    max_steps=150,
                    batch_size=16,
                    windows_batch_size=128,
                    inference_windows_batch_size=256,
                    **options,
                    enable_progress_bar=False,
                    logger=False,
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
        if out["yhat"].isna().any():
            raise ValueError(f"{self.name} did not return forecasts for every requested day")
        out["yhat"] = np.clip(out["yhat"], 0, None)
        return out[OUT_COLS]
