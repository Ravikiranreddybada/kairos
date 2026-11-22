"""Data contracts: fail loudly *before* bad data reaches a model.

Each check returns a ``CheckResult`` instead of raising, so the pipeline can
decide policy (block on ``error``, warn on ``warn``). Results are persisted
next to the model so every forecast is traceable to the data quality of its
training set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

Severity = Literal["ok", "warn", "error"]

SALES_SCHEMA: dict[str, str] = {
    "date": "datetime64[ns]",
    "store_id": "string",
    "sku_id": "string",
    "units_sold": "int",
    "price": "float",
    "on_promo": "bool",
    "stockout": "bool",
}


@dataclass
class CheckResult:
    name: str
    severity: Severity
    detail: str
    failing_rows: int = 0


@dataclass
class QualityReport:
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.severity != "error" for c in self.checks)

    def to_dict(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            "checks": [c.__dict__ for c in self.checks],
        }


def _dtype_family(series: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime64[ns]"
    if pd.api.types.is_bool_dtype(series):
        return "bool"
    if pd.api.types.is_integer_dtype(series):
        return "int"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series):
        return "string"
    return str(series.dtype)


def _max_gap_days(dates: pd.Series) -> int:
    """Largest calendar gap in one series; a single-row series has no gap (1 day by convention)."""
    gap = dates.diff().dt.days.max()
    return 1 if pd.isna(gap) else int(gap or 1)


def validate_sales(df: pd.DataFrame, max_gap_days: int = 3) -> QualityReport:
    report = QualityReport()

    missing = [c for c in SALES_SCHEMA if c not in df.columns]
    if missing:
        report.checks.append(CheckResult("schema.columns", "error", f"missing columns: {missing}"))
        return report
    wrong = {
        c: _dtype_family(df[c]) for c, want in SALES_SCHEMA.items() if _dtype_family(df[c]) != want
    }
    report.checks.append(
        CheckResult("schema.dtypes", "error" if wrong else "ok", f"unexpected dtypes: {wrong}" if wrong else "ok")
    )

    nulls = int(df[list(SALES_SCHEMA)].isna().sum().sum())
    report.checks.append(CheckResult("nulls", "error" if nulls else "ok", f"{nulls} null cells", nulls))

    neg = int((df.units_sold < 0).sum())
    report.checks.append(CheckResult("units.non_negative", "error" if neg else "ok", f"{neg} negative rows", neg))

    bad_price = int((df.price <= 0).sum())
    report.checks.append(CheckResult("price.positive", "error" if bad_price else "ok", f"{bad_price} rows", bad_price))

    dupes = int(df.duplicated(["date", "store_id", "sku_id"]).sum())
    report.checks.append(CheckResult("grain.unique", "error" if dupes else "ok", f"{dupes} duplicate keys", dupes))

    # Gaps: missing calendar days per series silently break lag features.
    gaps = (
        df.sort_values("date")
        .groupby(["store_id", "sku_id"])["date"]
        .apply(_max_gap_days)
    )
    worst = int(gaps.max()) if len(gaps) else 0
    sev: Severity = "error" if worst > max_gap_days else ("warn" if worst > 1 else "ok")
    report.checks.append(CheckResult("calendar.gaps", sev, f"max gap {worst} days"))

    stockout_share = float(df.stockout.mean())
    report.checks.append(
        CheckResult(
            "stockout.share",
            "warn" if stockout_share > 0.05 else "ok",
            f"{stockout_share:.2%} of rows censored by stockouts",
        )
    )

    # Freshness relative to the newest row (a stale feed is a silent killer).
    span = (df.date.max() - df.date.min()).days
    report.checks.append(CheckResult("history.length", "warn" if span < 365 else "ok", f"{span} days of history"))
    return report


# ---------------------------------------------------------------------------
# Row-level contracts for ingestion (P0-16, ADR-0029).
#
# ``validate_sales`` above judges a typed frame as a whole. Ingestion needs the
# opposite: take raw strings from a partner file, decide row by row, load the
# good rows and keep the bad ones with a reason code. Reason codes are stable
# strings (they are counted and stored): ``null:<col>``, ``bad_date``,
# ``bad_int:<col>``, ``bad_float:<col>``, ``bad_bool:<col>``, ``units_negative``,
# ``price_nonpositive``, ``negative_on_hand``, ``negative_on_order``, ``duplicate_key``.
# ---------------------------------------------------------------------------

INVENTORY_SCHEMA: dict[str, str] = {
    "store_id": "string",
    "sku_id": "string",
    "as_of": "datetime64[ns]",
    "on_hand_units": "int",
    "on_order_units": "int",
}

TABLE_SCHEMAS: dict[str, dict[str, str]] = {"fact_sales": SALES_SCHEMA, "fact_inventory": INVENTORY_SCHEMA}
TABLE_KEYS: dict[str, list[str]] = {
    "fact_sales": ["date", "store_id", "sku_id"],
    "fact_inventory": ["store_id", "sku_id", "as_of"],
}
_TRUE = {"true", "t", "yes", "y", "1"}
_FALSE = {"false", "f", "no", "n", "0"}


class SchemaDrift(ValueError):
    """The file's columns do not match the canonical table. Nothing is loaded."""


def check_columns(table: str, columns: list[str]) -> None:
    want = list(TABLE_SCHEMAS[table])
    missing = [c for c in want if c not in columns]
    extra = [c for c in columns if c not in want]
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing columns: {missing}")
        if extra:
            parts.append(f"unexpected columns: {extra}")
        raise SchemaDrift(f"{table} schema drift - " + "; ".join(parts) + f" (expected {want})")


def _col_reasons(raw: pd.Series, kind: str, col: str) -> tuple[pd.Series, pd.Series]:
    """Parse one raw string column. Returns (typed values, reason per row; '' when fine)."""
    s = raw.astype("string").str.strip()
    reason = pd.Series("", index=raw.index, dtype="object")
    blank = s.isna() | (s == "")
    reason[blank] = f"null:{col}"
    live = ~blank
    if kind == "string":
        return s, reason
    if kind == "datetime64[ns]":
        vals = pd.to_datetime(s.where(live), errors="coerce", format="mixed")
        reason[live & vals.isna()] = "bad_date"
        return vals, reason
    if kind == "bool":
        low = s.str.lower()
        vals_b = pd.Series(pd.NA, index=raw.index, dtype="object")
        vals_b[low.isin(_TRUE)] = True
        vals_b[low.isin(_FALSE)] = False
        reason[live & vals_b.isna()] = f"bad_bool:{col}"
        return vals_b, reason
    num = pd.to_numeric(s.where(live), errors="coerce")
    if kind == "int":
        whole = num.notna() & (num == num.round())
        reason[live & ~whole] = f"bad_int:{col}"
        return num.where(whole), reason
    finite = num.notna() & np.isfinite(num.astype("float64"))
    reason[live & ~finite] = f"bad_float:{col}"
    return num, reason


def split_rows(table: str, raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a raw (all-string) frame into (good typed rows, bad rows with ``source_row`` and ``reason``).

    ``source_row`` is the 1-based data-row number in the file. The first valid row owns a duplicate
    key; later ones are ``duplicate_key``. A row can carry several reasons, joined by ``;``.
    """
    check_columns(table, list(raw.columns))
    schema = TABLE_SCHEMAS[table]
    typed: dict[str, pd.Series] = {}
    reasons: list[pd.Series] = []
    for col, kind in schema.items():
        vals, why = _col_reasons(raw[col], kind, col)
        typed[col] = vals
        reasons.append(why)

    def add(mask: pd.Series, code: str) -> None:
        r = pd.Series("", index=raw.index, dtype="object")
        r[mask.fillna(False).astype(bool)] = code
        reasons.append(r)

    if table == "fact_sales":
        add(pd.to_numeric(typed["units_sold"], errors="coerce") < 0, "units_negative")
        add(pd.to_numeric(typed["price"], errors="coerce") <= 0, "price_nonpositive")
    else:
        add(pd.to_numeric(typed["on_hand_units"], errors="coerce") < 0, "negative_on_hand")
        add(pd.to_numeric(typed["on_order_units"], errors="coerce") < 0, "negative_on_order")

    def joined() -> pd.Series:
        return pd.Series([";".join(c for c in row if c) for row in zip(*reasons, strict=True)],
                         index=raw.index, dtype="object")

    reason = joined()
    # A duplicate key is judged only among rows that are otherwise valid: the first valid row owns it.
    clean = reason == ""
    key_frame = pd.DataFrame({k: typed[k] for k in TABLE_KEYS[table]})
    dup = pd.Series(False, index=raw.index)
    dup[clean] = key_frame[clean].duplicated(keep="first")
    add(dup, "duplicate_key")
    reason = joined()

    good_mask = reason == ""
    good = pd.DataFrame({c: typed[c] for c in schema})[good_mask].copy()
    for col, kind in schema.items():
        if kind == "int":
            good[col] = good[col].astype("int64")
        elif kind == "bool":
            good[col] = good[col].astype(bool)
        elif kind == "float":
            good[col] = good[col].astype("float64")
        elif kind == "string":
            good[col] = good[col].astype(str)
    good = good.reset_index(drop=True)
    bad = raw[~good_mask].copy()
    bad.insert(0, "source_row", [int(i) + 1 for i in bad.index])
    bad["reason"] = reason[~good_mask].values
    return good, bad.reset_index(drop=True)
