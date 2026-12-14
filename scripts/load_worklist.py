"""Measure HTTP worklist latency against a local synthetic serving fixture."""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from kairos.api.main import app
from kairos.bootstrap import build
from kairos.config import Settings
from kairos.data.synthetic import generate
from kairos.forecasting.pipeline import _publish


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skus", type=int, default=2000)
    parser.add_argument("--requests", type=int, default=32)
    parser.add_argument("--concurrency", type=int, default=4)
    opts = parser.parse_args()
    if min(opts.skus, opts.requests, opts.concurrency) < 1:
        parser.error("all counts must be positive")
    with TemporaryDirectory(prefix="kairos-scale-") as folder:
        settings = Settings(env="test", data_dir=Path(folder), rate_limit_per_min=10000, llm_provider="fake", read_only_api_keys=["test-benchmark-read"])
        system = build(settings)
        end = date.today() - timedelta(days=1)
        data = generate(n_stores=1, n_skus=opts.skus, days=120, end=end.isoformat())
        system.wh.load(data)
        horizon = settings.horizon_days
        run = system.forecasts.registry.new_run_id()
        # Constant baseline demand isolates serving cost from training at this scale.
        demand = data.sales.loc[~data.sales.stockout].groupby(["store_id", "sku_id"]).units_sold.mean()
        bottom = demand.rename("yhat").reset_index().merge(pd.DataFrame({
            "date": pd.date_range(end + timedelta(days=1), periods=horizon),
        }), how="cross")
        spread = 2 * np.sqrt(bottom.yhat)
        bottom = bottom.assign(lo=(bottom.yhat - spread).clip(lower=0),
                               hi=bottom.yhat + spread, model="load_fixture", run_id=run)
        hierarchy = bottom.groupby("date")["yhat"].sum().reset_index().assign(node="total", run_id=run)
        system.forecasts.registry.save_run(run, {"spec": {}, "data": {"end": end.isoformat()},
                                                 "metrics": {}, "gates": []}, {})
        system.forecasts.registry.promote(run, reason="isolated load benchmark fixture")
        _publish(system.wh, bottom, hierarchy)
        app.state.system = system
        with TestClient(app) as client:
            headers = {"X-API-Key": "test-benchmark-read"}

            def request(_: int) -> tuple[int, float]:
                start = time.perf_counter()
                response = client.get("/v1/inventory/worklist/S01?top_k=50", headers=headers)
                duration = (time.perf_counter() - start) * 1000
                if response.is_success and response.json()["skus_checked"] != opts.skus:
                    raise RuntimeError("worklist omitted SKUs")
                return response.status_code, duration

            warm_status, cold_ms = request(0)
            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=opts.concurrency) as pool:
                measured = list(pool.map(request, range(opts.requests)))
            duration = time.perf_counter() - start
            latencies = [latency for _, latency in measured]
            failed = sum(status != 200 for status, _ in measured)
            print(json.dumps({
                "skus": opts.skus, "forecast_rows": len(bottom), "requests": opts.requests,
                "concurrency": opts.concurrency, "failed_requests": failed,
                "first_request_ms": round(cold_ms, 1), "p50_ms": round(float(np.median(latencies)), 1),
                "p95_ms": round(float(np.percentile(latencies, 95)), 1),
                "requests_per_second": round(opts.requests / duration, 2),
                "transport": "in-process ASGI HTTP through TestClient; no WAN or TLS",
            }, indent=2))
            if failed or warm_status != 200:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
