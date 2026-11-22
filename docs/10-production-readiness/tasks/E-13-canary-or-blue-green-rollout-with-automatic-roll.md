---
id: E-13
title: Canary or blue-green rollout with automatic rollback
priority: P1
phase: 2
source: MD §7 (extra)
status: TODO
depends_on: [P0-08]
effort: 2d
adr: none
allowed:
  - NEW infra/k8s/rollout.yaml
  - NEW docs/07-runbooks/rollout.md
  - NEW tests/unit/test_rollout_config.py
tests:
  - .venv/bin/pytest tests/unit/test_rollout_config.py -q
verify:
  - .venv/bin/pytest tests/unit/test_rollout_config.py -q
---

# E-13 - Canary or blue-green rollout with automatic rollback

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 2d · Audit source: MD §7 (extra)

## Why
A bad build reaches all traffic at once. The only rollback is the model rollback.

## Current state (checked 2026-11-22)
- `infra/k8s/kairos.yaml` is a plain Deployment. `render.yaml` single service.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'kind: Deployment' infra/k8s/kairos.yaml
```

## Goal
Argo Rollouts (or Flagger) manifest: 10% -> 50% -> 100% with an analysis on 5xx rate and p95 latency from Prometheus, automatic abort and rollback. A runbook for manual promote/abort.

## Steps (do them in order)
1. Add `infra/k8s/rollout.yaml` (NEW) and `AnalysisTemplate`.
2. Write `docs/07-runbooks/rollout.md` (NEW).
3. Test: parse the manifest; assert steps, analysis metrics and an abort condition exist.

## Do not
- Do not delete the plain Deployment until the Rollout is documented as the default.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_rollout_config.py -q`: canary steps 10/50/100 and an analysis with failure limits.

## Verify
`taskctl verify E-13` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Config test passes.
- Evidence pasted. State clearly that no cluster run was done.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
