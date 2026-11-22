---
id: P1-09
title: Job orchestration: K8s Jobs with retries, timeouts, backfills
priority: P1
phase: 2
source: PDF P1#9; MD §3
status: TODO
depends_on: [E-02]
effort: 3d
adr: required: training as a job
allowed:
  - src/kairos/api/main.py
  - NEW src/kairos/ops/jobs.py
  - src/kairos/cli.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/config.py
  - infra/k8s/kairos.yaml
  - migrations/versions/*.py
  - pyproject.toml
  - uv.lock
  - NEW tests/unit/test_jobs.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_jobs.py -q
verify:
  - .venv/bin/pytest tests/unit/test_jobs.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
  - grep -q 'activeDeadlineSeconds' infra/k8s/kairos.yaml
---

# P1-09 - Job orchestration: K8s Jobs with retries, timeouts, backfills

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 3d · Audit source: PDF P1#9; MD §3

## Why
Training starts from an API call (`BackgroundTasks`) with no timeout. A crash can leave no trace.

## Current state (checked 2026-11-22)
- `src/kairos/api/main.py:262-279` `trigger_train` starts `train` in a background task. `infra/k8s/kairos.yaml` has a weekly CronJob `kairos-train` (`backoffLimit: 1`, no `activeDeadlineSeconds`).
- Run records: registry manifests only.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 262,280p src/kairos/api/main.py
grep -n 'CronJob' -A12 infra/k8s/kairos.yaml | head -30
```

## Goal
`POST /v1/admin/train` creates a `job_runs` row (queued) and, in cluster mode, creates a K8s Job (or enqueues for a worker). The job has `activeDeadlineSeconds`, `backoffLimit`, structured status (queued, running, succeeded, failed, timed_out) and a `GET /v1/admin/jobs/{id}` endpoint. Backfill command `kairos train --as-of DATE`. Default (no cluster) mode keeps today's in-process behaviour.

## Steps (do them in order)
1. Write ADR for training as a job. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add `job_runs` migration and a small `JobStore` (in-memory + Postgres).
3. Add `JobLauncher` Protocol: `InProcessLauncher` (today) and `K8sJobLauncher` (kubernetes client, optional extra).
4. Add job status endpoint and CLI flag `--as-of`.
5. Tests with fake launcher: state transitions, timeout marks `timed_out`, retry count respected, duplicate trigger returns the running job (409).

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not let two trainings write the registry at once (lock from E-02).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_jobs.py -q`: state machine, timeout, retry and duplicate-trigger behaviour with a fake launcher.

## Verify
`taskctl verify P1-09` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`, `grep -q 'activeDeadlineSeconds' infra/k8s/kairos.yaml`

## Done when
- Job states tested.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
