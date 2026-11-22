# ADR-0029: Data ingestion architecture (connectors, contracts, quarantine)

Status: Accepted · Date: 2026-11-22 · Extends ADR-0003 (Warehouse seam), ADR-0024 (Postgres warehouse)

## Context

The synthetic generator was the only data source. No client could use Kairos until real data could
enter without breaking the models. Bad rows must never reach `fact_sales` (stockout and lag logic
assume clean, unique, non-negative data), and a re-delivered file must not double the history.

## Decision

* **Connector Protocol.** `Connector.fetch(source) -> Iterator[RawFile(name, bytes)]`. A connector is
  read-only: it never touches the warehouse. First two: `csv` (file or directory) and `s3`
  (key prefix; CSV or Parquet). ERP/WMS adapters are plug-ins that implement the same Protocol.
  S3 credentials come from `Settings` only.
* **One pipeline** (`ingest/pipeline.py`): bytes -> all-string frame -> optional column rename
  (`--map`) -> contracts -> load good rows -> quarantine bad rows -> record the run.
* **Row-level contracts** live in `data/contracts.py` (`split_rows`). Every value is judged as a string
  first, so a bad cell never crashes the load. Reason codes are stable strings: `null:<col>`,
  `bad_date`, `bad_int:<col>`, `bad_float:<col>`, `bad_bool:<col>`, `units_negative`,
  `price_nonpositive`, `negative_on_hand`, `negative_on_order`, `duplicate_key`. A row may carry
  several, joined by `;`. For a duplicate key the first otherwise-valid row wins.
  `validate_sales` keeps its behaviour and runs on the loaded rows as an advisory quality report
  (never blocks: an incremental file is too short for its history and gap checks).
  Freshness and volume checks arrive with P2-11.
* **Schema drift is a hard stop.** Missing or extra columns (after mapping) reject the file with a
  message that names them. Nothing is loaded. The run is recorded as `rejected`.
* **Quarantine ratio.** If more than `ingest_max_quarantine_ratio` (default 0.5) of a file's rows fail, the
  whole file is rejected (a wrong delimiter or a shifted column would otherwise load garbage that
  happens to pass). Its bad rows are still written to `quarantine` for the data owner.
* **Idempotency by content hash.** `ingest_runs.file_hash` is the SHA-256 of the file bytes. A file with a
  `loaded` run for the same table is skipped (`skipped_duplicate`, no write). The file name does not
  matter. A rejected file does not block a corrected re-send. Loads are upserts by table key
  (`fact_sales`: date+store+sku; `fact_inventory`: store+sku+as_of), so a corrected file replaces rows.
* **One writer method.** `Warehouse.load_frames(frames)` (DuckDB and Postgres) writes only
  `fact_sales`, `fact_inventory` (upsert by key) and `quarantine`, `ingest_runs` (append) in one
  transaction. Any other table raises. `fact_forecast*` is still written only by `pipeline._publish`
  (invariant 3); `load(ds)` stays for the synthetic path.
* **Tables.** `ingest_runs` and `quarantine` are created by migration 0004 (Postgres) and by
  `load_frames` on first use (DuckDB). Timestamps are ISO-8601 UTC text so both backends store them alike.
  The ingest tables are not in the text-to-SQL snapshot or the `TABLES` allow-list: the copilot cannot read raw
  quarantined values.
* **CLI.** `kairos ingest csv|s3 <path> [--table] [--map SRC=CANON ...]` prints one JSON result per file and
  exits 1 when any file is rejected. DuckDB is single-writer: stop the API first (Postgres has no such limit).

## Consequences

* Dimension tables (`dim_*`) are not ingestable yet; the synthetic or a one-off load still creates them.
* Parquet needs `pyarrow`, which is not a core dependency; without it a Parquet file is rejected with an
  explicit message.
* P0-15 adds `tenant_id` to these tables like every other table.
