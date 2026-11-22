---
id: P2-06
title: Feature store discipline: one definition, skew test
priority: P2
phase: 3
source: PDF P2 ML#6
status: TODO
depends_on: []
effort: 2d
adr: none
allowed:
  - src/kairos/forecasting/features.py
  - src/kairos/forecasting/service.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/observability.py
  - NEW tests/unit/test_feature_skew.py
tests:
  - .venv/bin/pytest tests/unit/test_feature_skew.py -q
verify:
  - .venv/bin/pytest tests/unit/test_feature_skew.py -q
  - .venv/bin/pytest tests/unit/test_forecasting_math.py -q
---

# P2-06 - Feature store discipline: one definition, skew test

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 2d · Audit source: PDF P2 ML#6

## Why
PARTIAL: ADR-0017 stores the feature schema in the model artifact and a skew guard disables an incompatible model. There is no test that train features equal serve features numerically.

## Current state (checked 2026-11-22)
- `forecasting/features.py` (119 lines): `build_frame`, `future_frame`, `feature_columns`. `service.py:96-97` compares column names only (`missing = set(gbm.features) - set(feature_columns(...))`).
- ADR-0017 in `docs/05-decisions/0017-feature-schema-in-model-artifact.md`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 90,110p src/kairos/forecasting/service.py
grep -n 'def ' src/kairos/forecasting/features.py
```

## Goal
A numeric skew test: for fixed fixture series, the feature row built by the training path and by the serving path (`future_frame`) are equal within tolerance for every column that both can know. A runtime check logs a metric when a served feature value is outside the training range (`feature_out_of_range_total`).

## Steps (do them in order)
1. Write the equality test first and see it fail or pass honestly. If it exposes real skew, fix the code and say so in evidence.
2. Store training min/max per feature in the manifest. Add the runtime range check (log + metric, no blocking).

## Do not
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_feature_skew.py -q`: train vs serve feature equality; out-of-range metric.

## Verify
`taskctl verify P2-06` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/pytest tests/unit/test_forecasting_math.py -q`

## Done when
- Skew test passes.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
