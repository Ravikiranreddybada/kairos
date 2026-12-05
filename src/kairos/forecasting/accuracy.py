"""Realised served-forecast accuracy, excluding censored stockout demand."""
from __future__ import annotations

import pandas as pd

from kairos.data.protocol import WarehouseProtocol


def refresh(wh: WarehouseProtocol) -> pd.DataFrame:
    if not wh.has_table("fact_forecast_history"):
        return pd.DataFrame()
    rows = wh.query("""SELECT f.run_id, f.store_id, f.sku_id, f.date, f.yhat, f.lo, f.hi,
        s.units_sold, s.stockout FROM fact_forecast_history f JOIN fact_sales s
        ON (f.store_id=s.store_id AND f.sku_id=s.sku_id AND f.date=s.date) WHERE NOT s.stockout""")
    if rows.empty:
        return rows
    rows["abs_error"] = (rows.units_sold - rows.yhat).abs()
    rows["error"] = rows.units_sold - rows.yhat
    rows["covered"] = (rows.units_sold >= rows.lo) & (rows.units_sold <= rows.hi)
    out = rows.groupby(["run_id", "store_id", "sku_id"], as_index=False).agg(
        actual=("units_sold", "sum"), abs_error=("abs_error", "sum"), bias=("error", "mean"), coverage=("covered", "mean"), observations=("date", "count")
    )
    out["wape"] = out.abs_error / out.actual.clip(lower=1)
    wh.query("DROP TABLE IF EXISTS forecast_accuracy")
    # Warehouse protocol deliberately has no generic write; local and PG writers expose a safe table loader only for known domains.
    if hasattr(wh, "_con"):
        with wh.cursor() as cur:  # type: ignore[attr-defined]
            cur.register("_accuracy", out)
            cur.execute("CREATE TABLE forecast_accuracy AS SELECT * FROM _accuracy")
            cur.unregister("_accuracy")
    return out
