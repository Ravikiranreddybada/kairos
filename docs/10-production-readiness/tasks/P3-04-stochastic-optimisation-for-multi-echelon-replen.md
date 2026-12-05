---
id: P3-04
title: Stochastic optimisation for multi-echelon replenishment
priority: P3
phase: 4
source: PDF P3#4
status: DONE
depends_on: [P2-09, P2-07]
adr: required: multi-echelon optimiser
files:
  - NEW src/kairos/inventory/optimise.py
  - src/kairos/inventory/network.py
  - src/kairos/inventory/policy.py
  - pyproject.toml
  - docs/06-evaluation/results.md
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
  - uv.lock
---

# P3-04 - Stochastic optimisation for multi-echelon replenishment

> Priority P3 · Phase 4 · Source: PDF P3#4  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Policies are newsvendor-style per node plus DC pooling (ADR-0020).

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `inventory/network.py` (100 lines) pooling; `inventory/simulate.py` Monte-Carlo; `policy.py`.

## Goal
Two-stage stochastic programme over seeded scenarios: choose DC and store order quantities to minimise expected holding, stockout and transport cost under capacity and budget constraints.

## Build steps
1. Write one new ADR.
2. Implement with `scipy.optimize` (LP/SAA); no heavy solver dependency. Do not make it the default policy.

## Libraries
`scipy` (installed with scikit-learn; add it to `dependencies` when you import it).

## Constraints
- Keep results seeded and repeatable.

## Done when
- Seeded optimiser respects capacity and budget and is callable beside the current policy.
- ADR written.

## Deferred (not required to finish this task)
- Constraint tests.
- 200-scenario benchmark against the current policy. **Run it before making the optimiser the default.**

## Notes
Implemented ADR-0037 seeded SAA LP optimiser through SciPy, callable beside pooling; it is not the default policy.
