"""Data contracts: fail loudly *before* bad data reaches a model.

Each check returns a ``CheckResult`` instead of raising, so the pipeline can
decide policy (block on ``error``, warn on ``warn``). Results are persisted
next to the model so every forecast is traceable to the data quality of its
training set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
import yaml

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
        .apply(lambda s: int(s.diff().dt.days.fillna(1).max()))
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


# --------------------------------------------------------------------------
# Row-level contracts for ingested data (ADR-0030). ``validate_sales`` above
# judges a whole training set; these decide, row by row, what may be loaded.

Kind = Literal["str", "int", "float", "bool", "date"]
MAX_TEXT = 200
_BOOLS = {"true": True, "false": False, "1": True, "0": False, "yes": True, "no": False,
          "t": True, "f": False}


@dataclass(frozen=True)
class Column:
    name: str
    kind: Kind
    required: bool = True  # present in the file and non-empty in every row
    default: Any = None  # used when an optional column is absent or empty
    minimum: float | None = None
    maximum: float | None = None
    above: float | None = None  # exclusive minimum
    pattern: str | None = None


@dataclass(frozen=True)
class TableContract:
    columns: tuple[Column, ...]
    key: tuple[str, ...]
    references: dict[str, tuple[str, str]] = field(default_factory=dict)
    version: str | None = None  # newer values of this column replace older rows of a key


@dataclass(frozen=True)
class LoadRules:
    """Checks on a whole load. Breaking one blocks the file; rows are not quarantined one by one."""

    freshness_column: str | None = None
    max_age_days: int | None = None
    volume: dict[str, float] = field(default_factory=dict)


SPEC_DIR = Path(__file__).parent / "contract_specs"


def _load_specs() -> tuple[dict[str, TableContract], dict[str, LoadRules]]:
    docs = [yaml.safe_load(path.read_text()) for path in sorted(SPEC_DIR.glob("*.yaml"))]
    contracts: dict[str, TableContract] = {}
    rules: dict[str, LoadRules] = {}
    # load_order puts referenced tables first.
    for doc in sorted(docs, key=lambda d: d["load_order"]):
        contracts[doc["table"]] = TableContract(
            tuple(Column(**column) for column in doc["columns"]),
            tuple(doc["key"]),
            {name: (ref[0], ref[1]) for name, ref in doc.get("references", {}).items()},
            doc.get("version"),
        )
        fresh = doc.get("freshness", {})
        rules[doc["table"]] = LoadRules(
            fresh.get("column"), fresh.get("max_age_days"), doc.get("volume", {})
        )
    return contracts, rules


TABLE_CONTRACTS, LOAD_RULES = _load_specs()
TABLE_KEYS: dict[str, tuple[str, ...]] = {name: c.key for name, c in TABLE_CONTRACTS.items()}


@dataclass
class TableValidation:
    report: QualityReport
    good: pd.DataFrame  # canonical columns and dtypes, ready to load
    rejected: pd.DataFrame  # row_number (1-based data row), reasons (list), payload (dict)


def _blank(raw: pd.Series) -> pd.Series:
    blank = raw.isna()
    if not (pd.api.types.is_numeric_dtype(raw) or pd.api.types.is_datetime64_any_dtype(raw)):
        blank = blank | raw.astype("string").str.strip().eq("").fillna(True)
    return blank.astype(bool)


def _parse(raw: pd.Series, column: Column) -> pd.Series:
    """Values in the column's type; unparsable cells become missing."""
    if column.kind == "str":
        text = raw.astype("string").str.strip()
        if column.pattern:
            text = text.str.upper()
        return text.where(text.str.len() <= MAX_TEXT)
    if column.kind in ("int", "float"):
        number = pd.to_numeric(raw, errors="coerce").astype("float64")
        number = number.where(np.isfinite(number))
        return number.where(number % 1 == 0) if column.kind == "int" else number
    if column.kind == "bool":
        if pd.api.types.is_bool_dtype(raw):
            return raw.astype("boolean")
        text = raw.astype("string").str.strip().str.lower().str.removesuffix(".0")
        return text.map(_BOOLS, na_action="ignore").astype("boolean")
    if pd.api.types.is_datetime64_any_dtype(raw):
        values = raw.dt.tz_localize(None) if getattr(raw.dt, "tz", None) else raw
        return values.dt.normalize()
    # The calendar day as written: a time or offset must not move a sale to another day.
    day = raw.astype("string").str.strip().str.extract(r"^(\d{4}-\d{2}-\d{2})(?:[T ].*)?$")[0]
    return pd.to_datetime(day, format="%Y-%m-%d", errors="coerce")


def _finalise(values: pd.Series, column: Column) -> pd.Series:
    nullable = bool(values.isna().any())
    if column.kind == "int":
        return values.astype("Int64" if nullable else "int64")
    if column.kind == "float":
        return values.astype("float64")
    if column.kind == "bool":
        return values.astype("boolean" if nullable else "bool")
    if column.kind == "date":
        return values.astype("datetime64[ns]")
    return values.astype("str")


def validate_table(
    table: str,
    frame: pd.DataFrame,
    known: dict[tuple[str, str], set[str]] | None = None,
    today: pd.Timestamp | None = None,
) -> TableValidation:
    """Split ``frame`` into loadable rows and rejected rows with reason codes.

    ``known`` holds the ids already loaded for each referenced ``(table, column)``.
    """
    contract = TABLE_CONTRACTS[table]
    names = [c.name for c in contract.columns]
    frame = frame.reset_index(drop=True)
    report = QualityReport()
    missing = [c.name for c in contract.columns if c.required and c.name not in frame.columns]
    if missing:
        report.checks.append(
            CheckResult("schema.columns", "error", f"missing columns: {missing}", len(frame))
        )
        nothing = pd.DataFrame(columns=["row_number", "reasons", "payload"])
        return TableValidation(report, pd.DataFrame(columns=names), nothing)
    extra = sorted(set(map(str, frame.columns)) - set(names))
    if extra:
        report.checks.append(CheckResult("schema.extra_columns", "warn", f"ignored: {extra}"))

    today = today or pd.Timestamp.today().normalize()
    reasons: list[list[str]] = [[] for _ in range(len(frame))]

    def flag(mask: pd.Series, reason: str) -> None:
        aligned = mask.reindex(frame.index).fillna(False).to_numpy(dtype=bool)
        for index in np.flatnonzero(aligned):
            reasons[index].append(reason)

    parsed: dict[str, pd.Series] = {}
    for column in contract.columns:
        raw = (
            frame[column.name]
            if column.name in frame.columns
            else pd.Series([None] * len(frame), index=frame.index, dtype="object")
        )
        blank = _blank(raw)
        values = _parse(raw.where(~blank), column)
        if column.required:
            flag(blank, f"missing:{column.name}")
        flag(~blank & values.isna(), f"type:{column.name}")
        if column.default is not None:
            values = values.mask(blank, column.default)
        if column.kind in ("int", "float"):
            outside = pd.Series(False, index=frame.index)
            if column.minimum is not None:
                outside |= values < column.minimum
            if column.maximum is not None:
                outside |= values > column.maximum
            if column.above is not None:
                outside |= values <= column.above
            flag(outside, f"range:{column.name}")
        if column.kind == "date":
            flag(values > today, f"future_date:{column.name}")
        if column.pattern:
            flag(~values.str.fullmatch(column.pattern), f"format:{column.name}")
        reference = contract.references.get(column.name)
        if reference and known is not None:
            unknown = values.notna() & ~values.isin(known.get(reference, set()))
            flag(unknown, f"unknown_key:{column.name}")
        parsed[column.name] = values

    values_frame = pd.DataFrame(parsed, columns=names, index=frame.index)
    clean = values_frame.loc[[i for i, r in enumerate(reasons) if not r]]
    key = list(contract.key)
    if contract.version and len(clean):
        latest = clean.groupby(key)[contract.version].transform("max")
        older = clean[contract.version] < latest
        flag(older, "superseded_snapshot")
        clean = clean[~older]
    if len(clean):
        repeated = clean.duplicated(keep="first")  # identical rows: keep one
        flag(repeated, "duplicate_key")
        distinct = clean[~repeated]
        conflicting = distinct[distinct.duplicated(key, keep=False)]
        if len(conflicting):
            # Rows that disagree about one key: none of them can be trusted.
            keys = pd.MultiIndex.from_frame(conflicting[key])
            same_key = pd.Series(
                pd.MultiIndex.from_frame(distinct[key]).isin(keys), index=distinct.index
            )
            flag(same_key, "conflicting_key")

    accepted = [i for i, r in enumerate(reasons) if not r]
    good = values_frame.loc[accepted].reset_index(drop=True)
    for column in contract.columns:
        good[column.name] = _finalise(good[column.name], column)

    bad = [i for i, r in enumerate(reasons) if r]
    originals = frame.iloc[bad].astype(object)
    payloads = [
        {str(k): (None if pd.isna(v) else str(v)[:500]) for k, v in row.items()}
        for row in originals.to_dict(orient="records")
    ]
    rejected = pd.DataFrame(
        {
            "row_number": [i + 1 for i in bad],
            "reasons": [reasons[i] for i in bad],
            "payload": payloads,
        }
    )
    report.checks.append(
        CheckResult(
            "rows.valid",
            "warn" if bad else "ok",
            f"{len(good)} of {len(frame)} rows accepted",
            len(bad),
        )
    )
    return TableValidation(report, good, rejected)


def check_load(
    table: str,
    good: pd.DataFrame,
    previous_rows: list[int],
    latest_loaded: pd.Timestamp | None = None,
    today: pd.Timestamp | None = None,
) -> list[CheckResult]:
    """Freshness and volume failures for one file. ``previous_rows`` is newest first."""
    rules = LOAD_RULES[table]
    failures: list[CheckResult] = []
    today = today or pd.Timestamp.today().normalize()
    if rules.freshness_column and rules.max_age_days is not None and len(good):
        newest = good[rules.freshness_column].max()
        if latest_loaded is not None:  # a backfill of old rows is fine while newer data is loaded
            newest = max(newest, latest_loaded)
        age = (today - newest).days
        if age > rules.max_age_days:
            failures.append(
                CheckResult(
                    "freshness", "error", f"freshness: newest row is {age} days old "
                    f"(limit {rules.max_age_days})"
                )
            )
    volume = rules.volume
    recent = previous_rows[: int(volume.get("last_n_loads", 0))]
    if volume and len(recent) >= volume["min_history"]:
        typical = float(np.median(recent))
        low, high = typical * volume["min_ratio"], typical * volume["max_ratio"]
        if not low <= len(good) <= high:
            failures.append(
                CheckResult(
                    "volume", "error", f"volume: {len(good)} rows outside {low:.0f}-{high:.0f}"
                )
            )
    return failures
