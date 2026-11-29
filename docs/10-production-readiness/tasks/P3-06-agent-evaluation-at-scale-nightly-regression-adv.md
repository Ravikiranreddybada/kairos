---
id: P3-06
title: Agent evaluation at scale: nightly regression, adversarial suites, budgets
priority: P3
phase: 4
source: PDF P3#6
status: DEFERRED
depends_on: [P0-07]
adr: none
files:
  - src/kairos/evals/golden.jsonl
  - src/kairos/evals/runner.py
  - src/kairos/cli.py
  - .github/workflows/ci.yml
---

# P3-06 - Agent evaluation at scale: nightly regression, adversarial suites, budgets

> Priority P3 · Phase 4 · Source: PDF P3#6  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

**DEFERRED.** Not part of the build path. See [deferred work](../11-deferred.md).

## Why
PARTIAL: a 36-case golden set and a CI gate exist; a nightly real-model job exists.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `evals/golden.jsonl` 36 lines; `evals/runner.py`; `.github/workflows/ci.yml` job `nightly-real-model-eval`; thresholds in `evals/thresholds.json`.

## Goal
Grow the golden set to 150+ cases with `reference_sql`. Add an adversarial suite (from P0-07), a trend store of nightly results (JSON artifact per run + a small report), and alert on regression greater than a stated delta. Cost and latency budgets enforced for the real-model run.

## Build steps
1. Add cases (computed truth, never hard-coded numbers).
2. Add `kairos eval --history` report.
3. Update the nightly job to compare with the last run.

## Constraints
- Do not lower any threshold.

## Done when
- Larger golden set, eval history report and nightly comparison exist.

## Deferred (not required to finish this task)
- The whole task is evaluation.

## Notes
_Decisions taken, files touched, anything NOT RUN._
