---
id: P2-02
title: Hierarchical reconciliation with MinT (covariance-based)
priority: P2
phase: 3
source: PDF P2 ML#2
status: TODO
depends_on: []
effort: 2d
adr: none
allowed:
  - src/kairos/forecasting/reconcile.py
  - src/kairos/forecasting/pipeline.py
  - docs/06-evaluation/results.md
  - NEW tests/unit/test_mint.py
tests:
  - .venv/bin/pytest tests/unit/test_mint.py -q
verify:
  - .venv/bin/pytest tests/unit/test_mint.py -q
---

# P2-02 - Hierarchical reconciliation with MinT (covariance-based)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 2d · Audit source: PDF P2 ML#2

## Why
PARTIAL: OLS and structural-WLS reconciliation exist. MinT (minimum trace, shrinkage covariance) does not.

## Current state (checked 2026-11-22)
- `src/kairos/forecasting/reconcile.py` docstring `:1-14`: `W` choices are identity (OLS) and `diag(S @ 1)` (WLS-structural). `:37 reconcile`, `:50 reconcile_frame`.
- Used from `pipeline.py` when building `fact_forecast_hierarchy`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,72p src/kairos/forecasting/reconcile.py
grep -n 'reconcile' src/kairos/forecasting/pipeline.py
```

## Goal
Add `method='mint_shrink'`: W is the shrunk covariance of in-sample one-step residuals (Schäfer-Strimmer shrinkage). Add it as an option and compare with the existing methods on backtest folds. Coherence (children sum to parent) holds to 1e-6. Make it the default ONLY if it passes the gates on the standard dataset; otherwise keep the old default and record the result in `docs/06-evaluation/results.md`.

## Steps (do them in order)
1. Implement shrinkage covariance with numpy. Handle singular W.
2. Pass residuals from the backtest into `reconcile_frame`.
3. Tests: coherence; MinT equals OLS when W is identity; shrinkage on a known covariance; on the fixture, error is not worse than WLS (state the number).
4. Update `docs/06-evaluation/results.md` with the real numbers from a run.

## Do not
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_mint.py -q`: coherence, identity-W equals OLS, shrinkage maths.

## Verify
`taskctl verify P2-02` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Real numbers in results.md (paste the run output in evidence).
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
