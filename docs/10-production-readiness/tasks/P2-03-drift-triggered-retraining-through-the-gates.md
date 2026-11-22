---
id: P2-03
title: Drift-triggered retraining through the gates
priority: P2
phase: 3
source: PDF P2 ML#3
status: TODO
depends_on: [P1-09, P2-04]
effort: 3d
adr: none
allowed:
  - src/kairos/forecasting/monitor.py
  - src/kairos/ops/jobs.py
  - src/kairos/cli.py
  - infra/k8s/kairos.yaml
  - NEW tests/unit/test_drift_trigger.py
tests:
  - .venv/bin/pytest tests/unit/test_drift_trigger.py -q
verify:
  - .venv/bin/pytest tests/unit/test_drift_trigger.py -q
---

# P2-03 - Drift-triggered retraining through the gates

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 3d · Audit source: PDF P2 ML#3

## Why
PARTIAL: PSI drift with a noise floor exists and is reported. Nothing starts a retrain.

## Current state (checked 2026-11-22)
- `src/kairos/forecasting/monitor.py:35 psi`, `:50 psi_noise_floor`, `assess(...)` used by `service.py:330 model_health`. KS test: not present (check).
- Retrain only by cron or `POST /v1/admin/train`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,40p src/kairos/forecasting/monitor.py
grep -n 'def assess' -A12 src/kairos/forecasting/monitor.py
```

## Goal
A scheduled `drift-check` job evaluates feature PSI/KS and residual drift (from P2-04 realised errors). If thresholds are exceeded for K consecutive checks it launches a normal train job (P1-09). A retrain never auto-promotes: the gates decide. Cooldown prevents loops. Every trigger is logged with reasons and emitted as an event.

## Steps (do them in order)
1. Add KS test next to PSI. Add residual-drift check (rolling bias and coverage vs nominal).
2. Add `kairos drift-check` and a CronJob. State (last check, consecutive count) in `job_runs`.
3. Tests: no trigger below threshold; trigger after K breaches; cooldown; promotion still goes through gates (assert `evaluate_gates` called).

## Do not
- Every model change ships only through gates (`registry.evaluate_gates`, invariant 3). Keep stockout days censored (invariant 2) and lags horizon-safe (invariant 1).
- Do not write `fact_forecast` anywhere new.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_drift_trigger.py -q`: threshold, consecutive breaches, cooldown, gate usage.

## Verify
`taskctl verify P2-03` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Trigger logic tested.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
