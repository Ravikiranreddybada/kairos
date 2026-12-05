---
id: P1-03
title: Model registry on object storage (or MLflow) with immutable versions and lineage
priority: P1
phase: 2
source: PDF P1#3
status: DONE
depends_on: [P0-02]
adr: none
files:
  - src/kairos/forecasting/registry.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/forecasting/s3_store.py
  - src/kairos/cli.py
---

# P1-03 - Model registry on object storage (or MLflow) with immutable versions and lineage

> Priority P1 · Phase 2 · Source: PDF P1#3  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
P0-02 adds the S3 store. This task adds immutability and lineage so any model can be traced to its data and code.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/forecasting/registry.py:55 save_run`, `:86 promote`, `:98 rollback`; manifest is a JSON dict (`pipeline.py:~192-225`). `_mirror_mlflow` at `:114` is optional.
- Manifest lineage today: check which keys exist (`data_version`, seed, git sha?).

## Goal
Run folders are write-once (S3 object lock or a refusal to overwrite). The manifest records: code git SHA, config hash, data fingerprint (row counts + sha256 of the training frame), library versions, seed, parent champion. `kairos lineage <run_id>` prints it.

## Build steps
1. Add lineage fields in `pipeline.py` when building the manifest.
2. Make `save_run` raise if the run id exists (both stores).
3. Add `kairos lineage`.

## Constraints
- Do not change promotion gates (invariant 3).
- Do not write `fact_forecast` outside `pipeline._publish`.

## Done when
- Runs are write-once; manifest carries lineage; `kairos lineage <run_id>` prints it.

## Deferred (not required to finish this task)
- Overwrite-refusal and lineage tests.

## Notes
Built 2026-11-29: runs are write-once and training records code, configuration,
data, library, seed and parent-champion lineage, shown with `kairos lineage RUN_ID`.
