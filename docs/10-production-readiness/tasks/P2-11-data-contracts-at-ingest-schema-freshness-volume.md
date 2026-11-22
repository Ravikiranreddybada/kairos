---
id: P2-11
title: Data contracts at ingest: schema, freshness, volume checks that block bad loads
priority: P2
phase: 3
source: PDF P2 Platform#2
status: TODO
depends_on: [P0-16]
effort: 2d
adr: none
allowed:
  - src/kairos/data/contracts.py
  - src/kairos/ingest/pipeline.py
  - NEW contracts/sales.yaml
  - NEW contracts/inventory.yaml
  - NEW tests/unit/test_contracts_ingest.py
tests:
  - .venv/bin/pytest tests/unit/test_contracts_ingest.py -q
verify:
  - .venv/bin/pytest tests/unit/test_contracts_ingest.py -q
  - test -f contracts/sales.yaml
---

# P2-11 - Data contracts at ingest: schema, freshness, volume checks that block bad loads

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 2d · Audit source: PDF P2 Platform#2

## Why
PARTIAL: `validate_sales` checks quality. It does not block loads and has no freshness or volume checks.

## Current state (checked 2026-11-22)
- `data/contracts.py:66 validate_sales(df, max_gap_days)` returns `QualityReport` (`:42 passed`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,114p src/kairos/data/contracts.py
grep -rn 'validate_sales\|QualityReport' src | head
```

## Goal
Contracts for every ingested table: required columns and types, non-null keys, value ranges, freshness (max age of latest date), volume (row count within a band vs the last N loads). A failing contract blocks promotion of the load (data stays in staging) and raises an event. Contract definitions are data (`contracts/*.yaml`, NEW).

## Steps (do them in order)
1. Add contract files and a loader.
2. Add freshness and volume checks.
3. Make `ingest.pipeline` stop on failure; keep quarantine for row-level problems.
4. Tests: each check fails with a clear message; passing data loads.

## Do not
- Do not drop the row-level quarantine path.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_contracts_ingest.py -q`: schema, freshness, volume, blocking behaviour.

## Verify
`taskctl verify P2-11` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test -f contracts/sales.yaml`

## Done when
- Bad load is blocked in test.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
