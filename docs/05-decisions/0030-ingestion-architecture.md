# ADR-0030: Ingestion architecture

**Status:** Accepted

## Context

Only the synthetic generator could load data, and it replaces whole tables. Client data arrives
as files, repeats, and contains bad rows. It must enter safely and traceably.

## Decision

**Connectors only list and read.** A `Connector` has `name`, `list_files()` and `read(ref)`.
CSV (a file or directory) and S3 prefix connectors read CSV or Parquet. ERP and WMS adapters
implement the same protocol. Everything else belongs to one pipeline:
read -> map columns -> validate -> load good rows, quarantine bad ones -> record the run.

**Contracts.** `data/contracts.TABLE_CONTRACTS` defines columns, types, ranges, id patterns,
natural keys and references for the five planning tables. A file with missing required columns
or that cannot be parsed is rejected as a whole. A bad row goes to `quarantine` with reason
codes (`missing:`, `type:`, `range:`, `format:`, `future_date:`, `unknown_key:`,
`duplicate_key`, `conflicting_key`, `superseded_snapshot`, `stale_snapshot`). `stockout` and
`on_promo` are required: assuming "no stockout" would score censored demand (ADR-0004).

**Load semantics.** One transaction per file. Rows are upserted by natural key; dimension files
load before facts. Identical duplicates keep one copy; rows that disagree about a key are all
rejected. An inventory snapshot older than the loaded one never overwrites it.

**Idempotency.** A run is identified by the hash of file bytes, target table and column mapping.
A successful run is unique per (tenant, table, hash), so a repeat is skipped even when two runs
race. `--force` reloads and marks the earlier run `superseded`.

**Boundary.** Ingestion writes the five planning tables, `ingest_runs` and `quarantine` only.
It cannot write forecasts, the ledger or memory. Credentials come from `Settings`. Both
warehouse backends implement `load_frames`; `load(ds)` stays for the synthetic path.

## Consequences

- Re-running a job is safe, and every rejected row can be traced to its file and line.
- Upsert never deletes: a row removed at the source stays until corrected or reloaded.
- A file is read into memory; `ingest_max_file_bytes` (512 MiB) bounds it. Partition larger
  extracts.
- Skipping is per content, so a file that quarantined rows because reference data was missing
  needs `--force` after that data arrives.
- Training validation (`validate_sales`) is unchanged and still blocks bad histories, such as
  calendar gaps that no single file can reveal.
- The DuckDB single-writer rule applies: stop the API or ingest into Postgres.
- Freshness and volume checks are not included (plan task P2-11).

## Alternatives

- Replace tables on each load: simple, but one partial extract would erase history.
- Reject a whole file on any bad row: one typo would block a daily load.
- An orchestration or ELT framework: more than two connectors need at this stage; the protocol
  leaves room to call these functions from one later.
