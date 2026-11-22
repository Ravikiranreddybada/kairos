"""Ingest run: read -> map -> contracts -> load good rows -> quarantine bad rows -> record the run.

Idempotent: a file whose content hash was already loaded into the same table is skipped, so a retried
cron or a re-delivered file never doubles data. The pipeline writes only through ``Warehouse.load_frames``,
which accepts the fact tables and the two log tables (``quarantine``, ``ingest_runs``) and nothing else.
"""

from __future__ import annotations

import hashlib
import io
import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime

import pandas as pd

from kairos.config import Settings
from kairos.data.contracts import (
    TABLE_SCHEMAS,
    SchemaDrift,
    split_rows,
    validate_sales,
)
from kairos.data.protocol import INGEST_RUN_COLS, QUARANTINE_COLS, WarehouseProtocol
from kairos.ingest.base import Connector, IngestError, IngestResult, RawFile
from kairos.ingest.csv_connector import CsvConnector
from kairos.ingest.s3_connector import S3Connector


def build_connector(name: str, settings: Settings) -> Connector:
    if name == "csv":
        return CsvConnector()
    if name == "s3":
        return S3Connector.from_settings(settings)
    raise IngestError(f"unknown connector {name!r}; available: csv, s3")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _parse(f: RawFile) -> pd.DataFrame:
    """Raw file -> all-string frame (blank cells stay ''), so the contracts judge every value."""
    name = f.name.lower()
    if name.endswith(".parquet"):
        try:
            df = pd.read_parquet(io.BytesIO(f.data))
        except ImportError as e:
            raise IngestError("parquet files need the 'pyarrow' package (pip install pyarrow)") from e
        return df.astype("string").fillna("")
    try:
        return pd.read_csv(io.BytesIO(f.data), dtype=str, keep_default_na=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
        raise IngestError(f"cannot read {f.name} as CSV: {e}") from e


def _already_loaded(wh: WarehouseProtocol, table: str, file_hash: str) -> str | None:
    have = wh.query("SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_name = 'ingest_runs'")
    if int(have.n[0]) == 0:
        return None
    prior = wh.query("SELECT run_id FROM ingest_runs WHERE table_name = ? AND file_hash = ? AND status = 'loaded' "
                     "ORDER BY started_at LIMIT 1", [table, file_hash])
    return str(prior.run_id[0]) if len(prior) else None


def _run_row(r: IngestResult, started: str) -> pd.DataFrame:
    return pd.DataFrame([{
        "run_id": r.run_id, "connector": r.connector, "source": r.source, "table_name": r.table,
        "file_name": r.file, "file_hash": r.file_hash, "status": r.status, "rows_read": r.rows_read,
        "rows_loaded": r.rows_loaded, "rows_quarantined": r.rows_quarantined,
        "reasons": json.dumps(r.reasons, sort_keys=True), "error": r.error,
        "started_at": started, "finished_at": _now()}])[INGEST_RUN_COLS]


def _quarantine_rows(run_id: str, table: str, bad: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    stamp = _now()
    raw = [json.dumps({c: row[c] for c in columns}) for _, row in bad.iterrows()]
    return pd.DataFrame({"run_id": run_id, "table_name": table, "source_row": bad.source_row.astype(int),
                         "reason": bad.reason, "raw": raw, "created_at": stamp})[QUARANTINE_COLS]


def _ingest_file(wh: WarehouseProtocol, connector: Connector, source: str, f: RawFile, table: str,
                 mapping: Mapping[str, str] | None, max_ratio: float) -> IngestResult:
    started = _now()
    file_hash = hashlib.sha256(f.data).hexdigest()
    res = IngestResult(run_id=uuid.uuid4().hex[:16], connector=connector.name, source=source, file=f.name,
                       table=table, file_hash=file_hash, status="rejected")
    prior = _already_loaded(wh, table, file_hash)
    if prior:
        res.status, res.run_id = "skipped_duplicate", prior
        return res

    def reject(msg: str) -> IngestResult:
        res.error = msg
        wh.load_frames({"ingest_runs": _run_row(res, started)})
        return res

    try:
        raw = _parse(f)
        if mapping:
            raw = raw.rename(columns=dict(mapping))
        res.rows_read = len(raw)
        good, bad = split_rows(table, raw)
    except (IngestError, SchemaDrift) as e:
        return reject(str(e))
    if res.rows_read == 0:
        return reject(f"{f.name} has no rows")

    res.rows_quarantined = len(bad)
    res.reasons = dict(pd.Series([c for r in bad.reason for c in r.split(";")]).value_counts())
    res.reasons = {k: int(v) for k, v in sorted(res.reasons.items())}
    frames: dict[str, pd.DataFrame] = {}
    if res.rows_quarantined / res.rows_read > max_ratio:
        res.error = (f"{res.rows_quarantined} of {res.rows_read} rows failed the contracts "
                     f"(quarantine ratio above {max_ratio:.0%}); nothing was loaded")
    else:
        res.status, res.rows_loaded = "loaded", len(good)
        frames[table] = good
        if table == "fact_sales" and len(good):
            res.quality = validate_sales(good).to_dict()
    frames["ingest_runs"] = _run_row(res, started)  # before quarantine: quarantine.run_id references it
    if len(bad):
        frames["quarantine"] = _quarantine_rows(res.run_id, table, bad, list(TABLE_SCHEMAS[table]))
    wh.load_frames(frames)
    return res


def ingest(wh: WarehouseProtocol, connector: Connector, source: str, *, table: str = "fact_sales",
           mapping: Mapping[str, str] | None = None, max_quarantine_ratio: float = 0.5) -> list[IngestResult]:
    """Ingest every file the connector yields from ``source``. One result per file."""
    if table not in TABLE_SCHEMAS:
        raise IngestError(f"unsupported table {table!r}; ingestable: {sorted(TABLE_SCHEMAS)}")
    return [_ingest_file(wh, connector, source, f, table, mapping, max_quarantine_ratio)
            for f in connector.fetch(source)]
