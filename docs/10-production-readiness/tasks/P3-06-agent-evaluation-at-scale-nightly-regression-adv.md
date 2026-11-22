---
id: P3-06
title: Agent evaluation at scale: nightly regression, adversarial suites, budgets
priority: P3
phase: 4
source: PDF P3#6
status: TODO
depends_on: [P0-07]
effort: 1w
adr: none
allowed:
  - src/kairos/evals/golden.jsonl
  - src/kairos/evals/runner.py
  - src/kairos/cli.py
  - .github/workflows/ci.yml
  - NEW tests/unit/test_eval_history.py
tests:
  - .venv/bin/pytest tests/unit/test_eval_history.py -q
verify:
  - .venv/bin/pytest tests/unit/test_eval_history.py -q
  - test $(wc -l < src/kairos/evals/golden.jsonl) -ge 150
  - .venv/bin/kairos eval --gate
---

# P3-06 - Agent evaluation at scale: nightly regression, adversarial suites, budgets

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 1w · Audit source: PDF P3#6

## Why
PARTIAL: a 36-case golden set and a CI gate exist; a nightly real-model job exists.

## Current state (checked 2026-11-22)
- `evals/golden.jsonl` 36 lines; `evals/runner.py`; `.github/workflows/ci.yml` job `nightly-real-model-eval`; thresholds in `evals/thresholds.json`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
wc -l src/kairos/evals/golden.jsonl
cat src/kairos/evals/thresholds.json
```

## Goal
Grow the golden set to 150+ cases with `reference_sql`. Add an adversarial suite (from P0-07), a trend store of nightly results (JSON artifact per run + a small report), and alert on regression greater than a stated delta. Cost and latency budgets enforced for the real-model run.

## Steps (do them in order)
1. Add cases (computed truth, never hard-coded numbers).
2. Add `kairos eval --history` report.
3. Update the nightly job to compare with the last run.

## Do not
- Do not lower any threshold.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_eval_history.py -q`: history compare flags a regression above the delta.

## Verify
`taskctl verify P3-06` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test $(wc -l < src/kairos/evals/golden.jsonl) -ge 150`, `.venv/bin/kairos eval --gate`

## Done when
- 150+ cases; gate green.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
