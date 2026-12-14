"""Read-only planning metrics with explicit measures, dates and grouping."""
from datetime import date
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, Field

from kairos.data.warehouse import Warehouse

SalesGroup = Literal["category", "store", "sku", "year", "month"]
SalesPeriod = Literal["last_month", "this_month", "previous_month"]


class SalesTotalsIn(BaseModel):
    store_id: str | None = Field(None, max_length=32)
    sku_id: str | None = Field(None, max_length=32)
    group_by: SalesGroup | None = None
    metric: Literal["units", "revenue"] = "units"
    start: date | None = None
    end: date | None = None
    period: SalesPeriod | None = None
    month: int | None = Field(None, ge=1, le=12)


def sales_totals(wh: Warehouse, a: SalesTotalsIn) -> dict[str, Any]:
    as_of = wh.query("SELECT MAX(date) AS as_of FROM fact_sales").iloc[0].as_of
    if pd.isna(as_of):
        return {"error": "No sales history is available."}
    as_of = pd.Timestamp(as_of)
    start, end = a.start, a.end
    if a.period:
        if start or end:
            return {"error": "Choose a relative period or explicit dates."}
        current = as_of.to_period("M")
        period = current - {"this_month": 0, "last_month": 1, "previous_month": 2}[a.period]
        start, end = period.start_time.date(), period.end_time.date()
    if a.month:
        if start or end:
            return {"error": "Choose a named month or another date filter."}
        year = as_of.year - int(a.month > as_of.month)
        period = pd.Period(year=year, month=a.month, freq="M")
        start, end = period.start_time.date(), period.end_time.date()
    if start and end and start > end:
        return {"error": "Start date must be on or before end date."}
    group = {
        "category": "k.category",
        "store": "s.store_id",
        "sku": "s.sku_id",
        "year": "EXTRACT(YEAR FROM s.date)",
        "month": "CAST(DATE_TRUNC('month', s.date) AS DATE)",
    }.get(a.group_by or "")
    measure = "s.units_sold" if a.metric == "units" else "s.units_sold * s.price"
    filters = [("s.store_id = ?", a.store_id), ("s.sku_id = ?", a.sku_id),
               ("s.date >= ?", start), ("s.date <= ?", end)]
    where = " AND ".join(clause for clause, value in filters if value is not None)
    params: list[object] = [value for _, value in filters if value is not None]
    query = (
        f"SELECT {group + ' AS group_value, ' if group else ''}"
        f"ROUND(CAST(SUM({measure}) AS DECIMAL(28, 6)), 2) AS total, COUNT(*) AS observations "
        "FROM fact_sales s LEFT JOIN dim_sku k ON k.sku_id = s.sku_id"
    )
    if where:
        query += f" WHERE {where}"
    if group:
        query += " GROUP BY 1 ORDER BY total DESC, group_value LIMIT 50"
    frame = wh.query(query, params)
    rows = []
    for row in frame.itertuples():
        if row.observations:
            value = str(row.group_value) if group else None
            if a.group_by == "month" and value:
                value = value.split(" ")[0]
            rows.append({"group": value, "total": float(row.total)})
    return {
        "metric": a.metric, "group_by": a.group_by, "store_id": a.store_id, "sku_id": a.sku_id,
        "start": str(start) if start else None, "end": str(end) if end else None,
        "data_as_of": str(as_of.date()), "rows": rows,
    }
