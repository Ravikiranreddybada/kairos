"""read -> map -> validate -> load good rows, quarantine bad ones, record the run.

Each file is one transaction. A file is identified by the hash of its bytes,
target table and column mapping: loading the same content again is skipped
(``force`` reloads it, for example after missing reference data has arrived).
Only the five planning tables, ``ingest_runs`` and ``quarantine`` are written;
forecasts, the decision ledger and memory are out of reach (ADR-0030).
"""

from __future__ import annotations

import hashlib
import io
import json
import time
import uuid
from collections import Counter

import pandas as pd

from kairos.data.contracts import LOAD_RULES, TABLE_CONTRACTS, check_load, validate_table
from kairos.data.protocol import WarehouseProtocol
from kairos.data.warehouse import DuplicateIngest
from kairos.events import DomainEvent, bus
from kairos.ingest.base import Connector, IngestError, IngestResult, SourceRef, table_for
from kairos.observability import get_logger, span

log = get_logger(__name__)
Mapping = dict[str, dict[str, str]]  # {table: {source column: canonical column}}


def _parse(name: str, content: bytes) -> pd.DataFrame:
    if name.lower().endswith(".parquet"):
        try:
            return pd.read_parquet(io.BytesIO(content))
        except ImportError as exc:
            raise IngestError("Parquet needs pyarrow: pip install 'kairos[prod]'") from exc
    # Text columns first: the contract decides types, and "007" stays "007".
    return pd.read_csv(io.BytesIO(content), dtype=str, encoding="utf-8-sig")


def _file_hash(table: str, content: bytes, columns: dict[str, str]) -> str:
    header = json.dumps({"table": table, "mapping": columns}, sort_keys=True).encode()
    return hashlib.sha256(header + b"\0" + content).hexdigest()


def _inventory_not_older(wh: WarehouseProtocol, frame: pd.DataFrame) -> pd.Series:
    """False for snapshot rows older than what is already loaded for that store and SKU."""
    if frame.empty or not wh.has_table("fact_inventory"):
        return pd.Series(True, index=frame.index)
    current = wh.table("fact_inventory")[["store_id", "sku_id", "as_of"]].rename(
        columns={"as_of": "loaded_as_of"}
    )
    merged = frame[["store_id", "sku_id", "as_of"]].merge(
        current, on=["store_id", "sku_id"], how="left"
    )
    loaded = pd.to_datetime(merged["loaded_as_of"])
    keep = loaded.isna() | (merged["as_of"] >= loaded)
    return pd.Series(keep.to_numpy(), index=frame.index)


def _previous_rows(wh: WarehouseProtocol, table: str) -> list[int]:
    if not wh.has_table("ingest_runs"):
        return []
    found = wh.query(
        "SELECT rows_loaded FROM ingest_runs WHERE table_name = ? AND status = 'succeeded' "
        "ORDER BY finished_at DESC LIMIT 20",
        [table],
    )
    return [int(n) for n in found.rows_loaded]


def _partial_day_warning(wh: WarehouseProtocol, frame: pd.DataFrame) -> str:
    """Not an error (a late file is legitimate), but a new latest date with few series moves the
    data end date for all of them, so say so."""
    if frame.empty or not wh.has_table("fact_sales"):
        return ""
    latest = _latest_loaded(wh, "fact_sales")
    newest = frame["date"].max()
    if latest is None or newest <= latest:
        return ""
    known = len(wh.query("SELECT DISTINCT store_id, sku_id FROM fact_sales"))
    covered = len(frame.loc[frame["date"] == newest, ["store_id", "sku_id"]].drop_duplicates())
    if covered * 2 >= known:
        return ""
    return f"warning: the new latest date {newest.date()} has sales for only {covered} of {known} series"


def _latest_loaded(wh: WarehouseProtocol, table: str) -> pd.Timestamp | None:
    column = LOAD_RULES[table].freshness_column
    if not column or not wh.has_table(table):
        return None
    value = wh.query(f"SELECT MAX({column}) AS latest FROM {table}").latest.iloc[0]
    return None if pd.isna(value) else pd.Timestamp(value)


def _ingest_file(
    wh: WarehouseProtocol,
    connector: Connector,
    ref: SourceRef,
    table: str,
    columns: dict[str, str],
    force: bool,
) -> IngestResult:
    started = time.time()
    content = connector.read(ref)
    file_hash = _file_hash(table, content, columns)
    if not force and wh.ingest_run_exists(table, file_hash):
        return IngestResult(ref.name, table, "skipped", detail="this content is already loaded")

    run_id = uuid.uuid4().hex
    run: dict[str, object] = {
        "run_id": run_id,
        "connector": connector.name,
        "source": ref.name,
        "table_name": table,
        "file_hash": file_hash,
        "rows_read": 0,
        "rows_loaded": 0,
        "rows_quarantined": 0,
        "started_at": started,
        "error": None,
    }

    def reject(reason: str, rows: int = 0) -> IngestResult:
        run.update(status="rejected", rows_read=rows, error=reason[:1000], finished_at=time.time())
        wh.load_frames({}, run=run)
        log.warning("load blocked", fields={"table": table, "source": ref.name, "reason": reason})
        bus.publish(
            DomainEvent(
                "ingest.contract_failed",
                {"table": table, "source": ref.name, "run_id": run_id, "reason": reason},
            )
        )
        return IngestResult(ref.name, table, "rejected", run_id, rows_read=rows, detail=reason)

    try:
        raw = _parse(ref.name, content)
    except IngestError:
        raise
    except Exception as exc:  # any parser error means this file is unusable
        return reject(f"unreadable file: {type(exc).__name__}: {exc}")
    raw = raw.rename(columns=columns)
    if raw.columns.duplicated().any():
        repeated = sorted(set(map(str, raw.columns[raw.columns.duplicated()])))
        return reject(f"mapping produces repeated columns: {repeated}", len(raw))

    known = {
        reference: wh.distinct(*reference)
        for reference in TABLE_CONTRACTS[table].references.values()
    }
    result = validate_table(table, raw, known)
    failed = [c for c in result.report.checks if c.severity == "error"]
    if failed:
        return reject("; ".join(c.detail for c in failed), len(raw))

    good, rejected = result.good, result.rejected
    if table == "fact_inventory":
        keep = _inventory_not_older(wh, good)
        if not keep.all():
            stale = good[~keep]
            rejected = pd.concat(
                [
                    rejected,
                    pd.DataFrame(
                        {
                            "row_number": 0,  # position is lost after validation
                            "reasons": [["stale_snapshot"]] * len(stale),
                            "payload": stale.astype(str).to_dict(orient="records"),
                        }
                    ),
                ],
                ignore_index=True,
            )
            good = good[keep].reset_index(drop=True)

    if not force:  # --force is the deliberate backfill path
        broken = check_load(table, good, _previous_rows(wh, table), _latest_loaded(wh, table))
        if broken:
            return reject("; ".join(c.detail for c in broken), len(raw))

    finished = time.time()
    quarantine = pd.DataFrame(
        {
            "run_id": run_id,
            "table_name": table,
            "source_file": ref.name,
            "row_number": rejected["row_number"],
            "reasons": [json.dumps(r) for r in rejected["reasons"]],
            "payload": [json.dumps(p, default=str) for p in rejected["payload"]],
            "created_at": finished,
        }
    )
    run.update(
        status="succeeded",
        rows_read=len(raw),
        rows_loaded=len(good),
        rows_quarantined=len(rejected),
        finished_at=finished,
    )
    warning = _partial_day_warning(wh, good) if table == "fact_sales" else ""
    if warning:
        log.warning("partial load", fields={"table": table, "source": ref.name, "detail": warning})
    try:
        wh.load_frames({table: good}, run=run, quarantine=quarantine, supersede=force)
    except DuplicateIngest:
        return IngestResult(ref.name, table, "skipped", detail="loaded by a concurrent run")
    reasons = Counter(reason for row in rejected["reasons"] for reason in row)
    return IngestResult(
        ref.name,
        table,
        "succeeded",
        run_id,
        rows_read=len(raw),
        rows_loaded=len(good),
        rows_quarantined=len(rejected),
        reasons=dict(sorted(reasons.items())),
        detail=warning,
    )


def ingest(
    wh: WarehouseProtocol,
    connector: Connector,
    *,
    mapping: Mapping | None = None,
    table: str | None = None,
    force: bool = False,
    max_file_bytes: int = 512 * 1024 * 1024,
) -> list[IngestResult]:
    """Load every file the connector offers, referenced tables first."""
    mapping = mapping or {}
    unknown = sorted(set(mapping) - set(TABLE_CONTRACTS))
    if unknown:
        raise IngestError(f"mapping names unknown tables {unknown}")
    plan = [(table_for(ref.name, table), ref) for ref in connector.list_files()]
    too_large = [ref.name for _, ref in plan if ref.size > max_file_bytes]
    if too_large:
        raise IngestError(f"files over {max_file_bytes} bytes: {too_large}")
    order = list(TABLE_CONTRACTS)
    plan.sort(key=lambda item: (order.index(item[0]), item[1].name))

    results = []
    for target, ref in plan:
        with span("ingest.file", table=target, source=ref.name) as record:
            outcome = _ingest_file(wh, connector, ref, target, mapping.get(target, {}), force)
            record.update(
                status=outcome.status,
                loaded=outcome.rows_loaded,
                quarantined=outcome.rows_quarantined,
            )
        results.append(outcome)
    return results
