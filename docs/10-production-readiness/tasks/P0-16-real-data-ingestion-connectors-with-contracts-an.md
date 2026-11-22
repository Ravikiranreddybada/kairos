---
id: P0-16
title: Real data ingestion connectors with contracts and quarantine
priority: P0
phase: 1
source: PDF P0#16
status: DONE
depends_on: [P0-01, P0-17]
effort: 5d
adr: required: ingestion architecture
allowed:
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
  - NEW tests/fixtures/sales_good.csv
  - NEW tests/fixtures/sales_bad.csv
  - NEW tests/unit/test_ingest.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_ingest.py -q
verify:
  - .venv/bin/pytest tests/unit/test_ingest.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -q 'ingest' src/kairos/cli.py
---

# P0-16 - Real data ingestion connectors with contracts and quarantine

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 5d · Audit source: PDF P0#16

## Why
Only the synthetic generator loads data. No client can use Kairos until real data can enter safely.

## Current state (checked 2026-11-22)
- `src/kairos/data/synthetic.py` is the only data source. `bootstrap.seed()` calls `wh.load(generate(...))`.
- `src/kairos/data/contracts.py:66 validate_sales(df, max_gap_days)` returns a `QualityReport` (see `:42 passed`). Check how and where it is used (grep).
- `Warehouse.load(ds: SyntheticDataset)` takes a synthetic dataset type only.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -rn 'validate_sales' src tests | head
sed -n 1,50p src/kairos/data/contracts.py
```

## Goal
A `Connector` Protocol with CSV and S3-prefix (Parquet/CSV) connectors first; ERP/WMS adapters are plug-ins that follow the same Protocol. An ingest run: read -> map to canonical schema -> validate with contracts -> load good rows -> write bad rows to a `quarantine` table with reason codes. Runs are recorded (`ingest_runs`) and idempotent (same file hash = no duplicate load). CLI: `kairos ingest <connector> <path>`.

## Steps (do them in order)
1. Write ADR for the ingestion architecture. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Create NEW package `src/kairos/ingest/` with `base.py` (Protocol, `IngestResult`), `csv_connector.py`, `s3_connector.py`, `pipeline.py`.
3. Extend `data/contracts.py` with schema, null, range and key checks per table (P2-11 adds freshness and volume). Keep `validate_sales` behaviour.
4. Add `Warehouse.load_frames(frames)` (both backends). Keep `load(ds)` for the synthetic path.
5. Add `quarantine` and `ingest_runs` tables by migration.
6. Add CLI `kairos ingest`. Add `tests/fixtures/sales_good.csv`, `sales_bad.csv` (NEW).
7. Tests: good file loads; bad rows are quarantined with reasons; re-run of the same file does nothing; schema drift (extra/missing column) is rejected with a clear error.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not read credentials from anywhere except `Settings`.
- Do not let a connector write outside the quarantine/ingest tables and the fact tables.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_ingest.py -q`: good/bad/duplicate/drift cases through the CSV connector on DuckDB.

## Verify
`taskctl verify P0-16` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -q 'ingest' src/kairos/cli.py`

## Done when
- Bad rows land in quarantine with reasons.
- Idempotent re-run proven.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
