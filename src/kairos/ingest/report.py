"""Read-only onboarding data-quality summary."""
from __future__ import annotations

from typing import Any

from kairos.data.contracts import validate_sales


def quality_report(warehouse: Any) -> dict[str, Any]:
    if not warehouse.has_table("fact_sales"):
        return {"contract": {"passed": False, "checks": []}, "quarantine_rows": 0,
                "coverage": {"rows": 0, "skus": 0, "stores": 0, "start": None, "end": None},
                "ready_to_train": False}
    sales = warehouse.sales()
    contract = validate_sales(sales)
    coverage = {"rows": len(sales), "skus": int(sales.sku_id.nunique()) if not sales.empty else 0,
                "stores": int(sales.store_id.nunique()) if not sales.empty else 0,
                "start": str(sales.date.min().date()) if not sales.empty else None,
                "end": str(sales.date.max().date()) if not sales.empty else None}
    quarantine = warehouse.query("SELECT count(*) AS n FROM quarantine").iloc[0, 0] if warehouse.has_table("quarantine") else 0
    return {"contract": contract.to_dict(), "quarantine_rows": int(quarantine), "coverage": coverage,
            "ready_to_train": bool(contract.passed and coverage["skus"] and coverage["stores"])}
