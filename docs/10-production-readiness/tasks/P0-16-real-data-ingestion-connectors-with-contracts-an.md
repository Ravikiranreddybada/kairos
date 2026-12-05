---
id: P0-16
title: Real data ingestion connectors with contracts and quarantine
priority: P0
phase: 1
source: PDF P0#16
status: DONE
depends_on: [P0-01, P0-17]
adr: required: ingestion architecture
files:
  - NEW src/kairos/ingest/__init__.py
  - NEW src/kairos/ingest/base.py
  - NEW src/kairos/ingest/csv_connector.py
  - NEW src/kairos/ingest/s3_connector.py
  - NEW src/kairos/ingest/pipeline.py
  - src/kairos/data/contracts.py
  - src/kairos/data/warehouse.py
  - src/kairos/data/pg_warehouse.py
  - src/kairos/data/protocol.py
  - src/kairos/cli.py
  - src/kairos/config.py
  - migrations/versions/*.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
---

# P0-16 - Real data ingestion connectors with contracts and quarantine

> Priority P0 · Phase 1 · Source: PDF P0#16  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Only the synthetic generator loads data. No client can use Kairos until real data can enter safely.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/data/synthetic.py` is the only data source. `bootstrap.seed()` calls `wh.load(generate(...))`.
- `src/kairos/data/contracts.py:66 validate_sales(df, max_gap_days)` returns a `QualityReport` (see `:42 passed`). Check how and where it is used (grep).
- `Warehouse.load(ds: SyntheticDataset)` takes a synthetic dataset type only.

## Goal
A `Connector` Protocol with CSV and S3-prefix (Parquet/CSV) connectors first; ERP/WMS adapters are plug-ins that follow the same Protocol. An ingest run: read -> map to canonical schema -> validate with contracts -> load good rows -> write bad rows to a `quarantine` table with reason codes. Runs are recorded (`ingest_runs`) and idempotent (same file hash = no duplicate load). CLI: `kairos ingest <connector> <path>`.

## Build steps
1. Write the ADR for the ingestion architecture. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Create NEW package `src/kairos/ingest/` with `base.py` (Protocol, `IngestResult`), `csv_connector.py`, `s3_connector.py`, `pipeline.py`.
3. Extend `data/contracts.py` with schema, null, range and key checks per table (P2-11 adds freshness and volume). Keep `validate_sales` behaviour.
4. Add `Warehouse.load_frames(frames)` (both backends). Keep `load(ds)` for the synthetic path.
5. Add `quarantine` and `ingest_runs` tables by migration.

## Constraints
- Do not read credentials from anywhere except `Settings`.
- Do not let a connector write outside the quarantine/ingest tables and the fact tables.

## Done when
- `kairos ingest` loads good rows, quarantines bad rows with reasons, and skips a repeated file.
- Ingestion ADR written.

## Deferred (not required to finish this task)
- Ingestion tests and CSV fixtures.
- ERP/WMS adapters against a real source.

## Notes
Built 2026-11-29. Design: ADR-0030.
- `ingest/` (CSV and S3 connectors, pipeline), table contracts, `load_frames` on both backends, migration 0005, `kairos ingest`.
- One-off checks: local, Postgres and S3 (MinIO) loads, quarantine reasons, repeat skipped, forced reload, stale snapshot, missing columns.
- NOT RUN: ingestion tests and fixtures, ERP/WMS adapters.
