---
id: P1-09
title: Job orchestration: K8s Jobs with retries, timeouts, backfills
priority: P1
phase: 2
source: PDF P1#9; MD §3
status: TODO
depends_on: [E-02]
adr: required: training as a job
files:
  - src/kairos/api/main.py
  - NEW src/kairos/ops/jobs.py
  - src/kairos/cli.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/config.py
  - infra/k8s/kairos.yaml
  - migrations/versions/*.py
  - pyproject.toml
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
  - uv.lock
---

# P1-09 - Job orchestration: K8s Jobs with retries, timeouts, backfills

> Priority P1 · Phase 2 · Source: PDF P1#9; MD §3  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Training starts from an API call (`BackgroundTasks`) with no timeout. A crash can leave no trace.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/api/main.py:262-279` `trigger_train` starts `train` in a background task. `infra/k8s/kairos.yaml` has a weekly CronJob `kairos-train` (`backoffLimit: 1`, no `activeDeadlineSeconds`).
- Run records: registry manifests only.

## Goal
`POST /v1/admin/train` creates a `job_runs` row (queued) and, in cluster mode, creates a K8s Job (or enqueues for a worker). The job has `activeDeadlineSeconds`, `backoffLimit`, structured status (queued, running, succeeded, failed, timed_out) and a `GET /v1/admin/jobs/{id}` endpoint. Backfill command `kairos train --as-of DATE`. Default (no cluster) mode keeps today's in-process behaviour.

## Build steps
1. Write the ADR for training as a job. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Add `job_runs` migration and a small `JobStore` (in-memory + Postgres).
3. Add `JobLauncher` Protocol: `InProcessLauncher` (today) and `K8sJobLauncher` (kubernetes client, optional extra).
4. Add job status endpoint and CLI flag `--as-of`.

## Libraries
`kubernetes` client in a new optional extra.

## Constraints
- Do not let two trainings write the registry at once (lock from E-02).

## Done when
- Training runs through a `JobLauncher` (in-process default, K8s optional) with a job status endpoint.
- ADR written.

## Deferred (not required to finish this task)
- State-transition tests with a fake launcher.
- Running real K8s Jobs.

## Notes
_Decisions taken, files touched, anything NOT RUN._
