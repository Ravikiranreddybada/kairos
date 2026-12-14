"""Forecast value-add aggregation for the human decision feedback loop."""
from __future__ import annotations

from typing import Any


def aggregate(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("model_error") is not None:
            groups.setdefault((row.get("decided_by") or "unknown", row["sku_id"]), []).append(row)
    result = []
    for (planner, sku_id), items in sorted(groups.items()):
        model = sum(float(item["model_error"]) for item in items)
        human = sum(float(item["planner_error"]) for item in items)
        result.append({"planner": planner, "category": sku_id, "sku_id": sku_id, "outcomes": len(items),
                       "model_mae": round(model / len(items), 2), "planner_mae": round(human / len(items), 2),
                       "fva_pct": round(100 * (model - human) / model, 1) if model else None})
    return result
