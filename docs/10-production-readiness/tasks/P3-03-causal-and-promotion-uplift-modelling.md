---
id: P3-03
title: Causal and promotion uplift modelling
priority: P3
phase: 4
source: PDF P3#3
status: DONE
depends_on: [P2-04]
adr: required: causal uplift
files:
  - NEW src/kairos/forecasting/uplift.py
  - src/kairos/forecasting/service.py
  - docs/06-evaluation/results.md
  - src/kairos/data/synthetic.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
---

# P3-03 - Causal and promotion uplift modelling

> Priority P3 · Phase 4 · Source: PDF P3#3  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Price, promotion and weather effects are mixed into baseline demand.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `/v1/whatif/promo` exists (`api/main.py:149`) using promo features of the GBM (`service.py` what-if).

## Goal
Separate baseline from uplift: elasticity estimates (log-log with controls, or double ML) with confidence intervals. What-if outputs state the method and its uncertainty. Weather only if data is ingested (P0-16).

## Build steps
1. Write one new ADR.
2. Implement the estimators in `forecasting/uplift.py` (NEW) and wire them into what-if.

## Libraries
`scikit-learn` and `statsmodels` (already installed) are enough for a first version.

## Constraints
- Do not claim causality without stating assumptions in the ADR.

## Done when
- Estimators return elasticity with confidence intervals; what-if states method and uncertainty; ADR states assumptions.

## Deferred (not required to finish this task)
- Planted-effect recovery test.
- Validation on held-out promo events.

## Notes
Implemented ADR-0036 observational log-log uplift estimate with HC3 confidence interval in promo what-if responses.
