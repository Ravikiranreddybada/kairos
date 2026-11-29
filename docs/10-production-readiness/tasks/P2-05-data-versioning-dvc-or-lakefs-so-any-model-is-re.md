---
id: P2-05
title: Data versioning (DVC or lakeFS) so any model is reproducible
priority: P2
phase: 3
source: PDF P2 ML#5
status: TODO
depends_on: [P1-03]
adr: none
files:
  - NEW src/kairos/data/snapshot.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/cli.py
  - pyproject.toml
  - uv.lock
---

# P2-05 - Data versioning (DVC or lakeFS) so any model is reproducible

> Priority P2 · Phase 3 · Source: PDF P2 ML#5  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: synthetic data is seeded (bit-for-bit). Real data changes. A model must point to the exact data.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- P1-03 adds a data fingerprint to the manifest.
- `docs/README.md` says numbers are reproducible from seed 7 (synthetic only).

## Goal
Training reads a pinned snapshot id (lakeFS commit or DVC hash or a Parquet snapshot path + sha256). The manifest stores it. `kairos reproduce <run_id>` re-trains from the recorded snapshot and compares metrics within a stated tolerance.

## Build steps
1. Add the `DataSnapshot` abstraction with a local-Parquet implementation first (DVC/lakeFS plug in behind it).
2. Add `kairos reproduce`.

## Libraries
A Parquet writer (`pyarrow`) if you do not use DuckDB's own; `dvc` or a lakeFS client only if you add that backend.

## Done when
- Training records a snapshot id; `kairos reproduce <run_id>` re-trains from it.

## Deferred (not required to finish this task)
- Identical-metrics reproduction test.

## Notes
_Decisions taken, files touched, anything NOT RUN._
