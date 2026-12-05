"""Re-train a run from its snapshot and compare the metrics. Touches nothing that is served."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from kairos.config import Settings
from kairos.data.warehouse import Warehouse
from kairos.forecasting import snapshot
from kairos.forecasting.pipeline import train
from kairos.forecasting.registry import Registry


def reproduce(
    registry: Registry, settings: Settings, run_id: str, tolerance: float = 0.01
) -> dict[str, Any]:
    manifest = registry.load_manifest(run_id)
    recorded = manifest.get("data", {}).get("snapshot")
    if not recorded:
        raise ValueError(f"run {run_id} has no data snapshot")
    frames = snapshot.load(registry.store, recorded)
    settings = settings.model_copy(update=manifest.get("settings", {}))
    wh = Warehouse(":memory:")
    try:
        wh.load_frames({"fact_sales": frames["fact_sales"], "dim_sku": frames["dim_sku"]})
        with tempfile.TemporaryDirectory() as scratch:
            again = train(
                wh,
                settings,
                promote=False,
                registry=Registry(Path(scratch)),
                tuned_params=(manifest.get("tuning") or {}).get("params"),
            )
    finally:
        wh.close()
    compared = {
        name: {"recorded": value, "reproduced": again.metrics.get(name)}
        for name, value in manifest["metrics"].items()
        if name in ("wape", "bias", "mase", "coverage_empirical")
    }
    within = all(
        row["reproduced"] is not None and abs(row["reproduced"] - row["recorded"]) <= tolerance
        for row in compared.values()
    )
    return {"run_id": run_id, "tolerance": tolerance, "matches": within, "metrics": compared}
