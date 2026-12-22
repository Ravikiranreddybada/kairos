"""Read-only onboarding data-quality summary."""

from __future__ import annotations

from typing import Any

from kairos.config import Settings
from kairos.data.contracts import validate_sales
from kairos.data.protocol import WarehouseProtocol
from kairos.forecasting.backtest import make_folds
from kairos.forecasting.features import KEYS

INPUTS = {
    "fact_sales": "sales.csv",
    "dim_sku": "skus.csv",
    "dim_store": "stores.csv",
    "dim_supplier": "suppliers.csv",
}


def quality_report(
    warehouse: WarehouseProtocol, settings: Settings | None = None
) -> dict[str, Any]:
    missing = [
        file for table, file in INPUTS.items()
        if not warehouse.has_table(table)
        or warehouse.query(f"SELECT 1 FROM {table} LIMIT 1").empty
    ]
    blockers = [f"Upload {', '.join(missing)}."] if missing else []
    coverage: dict[str, int | str | None] = {"rows": 0, "skus": 0, "stores": 0, "start": None, "end": None}
    contract: dict[str, object] = {"passed": False, "checks": []}
    if "sales.csv" not in missing:
        sales = warehouse.sales()
        if sales.empty:
            blockers.append("Upload valid daily sales rows.")
        else:
            quality = validate_sales(sales)
            contract = quality.to_dict()
            coverage = {
                "rows": len(sales),
                "skus": int(sales.sku_id.nunique()),
                "stores": int(sales.store_id.nunique()),
                "start": str(sales.date.min().date()),
                "end": str(sales.date.max().date()),
            }
            blockers.extend(check.detail for check in quality.checks if check.severity == "error")
            if settings is not None:
                horizon = settings.horizon_days
                folds = make_folds(sales.date.max(), horizon, settings.backtest_folds)
                clean = sales.loc[~sales.stockout]
                cutoff = folds[0].cutoff
                counts = clean.loc[clean.date <= cutoff].groupby(KEYS).size()
                if counts.empty or counts.max() < horizon + 7:
                    days = horizon * (settings.backtest_folds + 1) + 7
                    blockers.append(
                        f"Provide at least {days} days of daily history with enough in-stock sales before the first backtest."
                    )
                if any(
                    not ((clean.date > fold.cutoff) & (clean.date <= fold.test_end)).any()
                    for fold in folds
                ):
                    blockers.append(
                        "Each backtest window needs sales rows from days when items were in stock."
                    )
    quarantine = (
        warehouse.query("SELECT count(*) AS n FROM quarantine").iloc[0, 0]
        if warehouse.has_table("quarantine")
        else 0
    )
    return {
        "contract": contract,
        "quarantine_rows": int(quarantine),
        "coverage": coverage,
        "ready_to_train": not blockers,
        "train_blockers": blockers,
    }
