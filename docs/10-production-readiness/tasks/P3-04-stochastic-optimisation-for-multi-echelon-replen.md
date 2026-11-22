---
id: P3-04
title: Stochastic optimisation for multi-echelon replenishment
priority: P3
phase: 4
source: PDF P3#4
status: TODO
depends_on: [P2-09, P2-07]
effort: 2w
adr: required: multi-echelon optimiser
allowed:
  - NEW src/kairos/inventory/optimise.py
  - src/kairos/inventory/network.py
  - src/kairos/inventory/policy.py
  - pyproject.toml
  - uv.lock
  - NEW tests/unit/test_optimise.py
  - docs/06-evaluation/results.md
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_optimise.py -q
verify:
  - .venv/bin/pytest tests/unit/test_optimise.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
---

# P3-04 - Stochastic optimisation for multi-echelon replenishment

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 2w · Audit source: PDF P3#4

## Why
Policies are newsvendor-style per node plus DC pooling (ADR-0020).

## Current state (checked 2026-11-22)
- `inventory/network.py` (100 lines) pooling; `inventory/simulate.py` Monte-Carlo; `policy.py`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,30p src/kairos/inventory/network.py
```

## Goal
Two-stage stochastic programme over simulated scenarios (seeded): choose DC and store order quantities to minimise expected holding + stockout + transport cost under capacity and budget constraints. Compare with the current policy on the simulator: report cost and service level.

## Steps (do them in order)
1. Write ADR. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Implement with `scipy.optimize` (LP/SAA) first; no heavy solver dependency.
3. Benchmark vs current policy over 200 seeded scenarios; document the result.
4. Tests: optimiser never violates constraints; beats or matches current policy on the benchmark (state numbers).

## Do not
- Keep results seeded and repeatable.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_optimise.py -q`: constraint satisfaction; benchmark vs baseline.

## Verify
`taskctl verify P3-04` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`

## Done when
- Benchmark numbers in evidence.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
