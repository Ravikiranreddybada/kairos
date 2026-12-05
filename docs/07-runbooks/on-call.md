# On-call guide

Kairos is a portfolio project: no rota or pager exists. This is what an on-call engineer would follow.

## First five minutes

1. Check `/healthz` (process alive) and `/readyz` (able to serve).
2. Run `kairos doctor` for configuration, role and row-level-security faults.
3. Run `kairos ledger-verify`. A broken chain outranks everything else.
4. Look for `load blocked`, `features outside training range` and `drift triggered retraining` in the logs.

## Alerts (`infra/alerts.yml`)

| Alert | Severity | Means | Runbook |
|---|---|---|---|
| KairosAvailabilityBurnRate | page | 5xx share is burning the error budget | [availability](incident-playbook.md#availability-burn) |
| KairosLatencyBurnRate | page | p95 above 2 s for 15 min | [latency](incident-playbook.md#latency-burn) |
| KairosLedgerChainBroken | page | audit hash chain fails verification | [ledger](incident-playbook.md#ledger-chain) |
| KairosLlmBreakerOpen | ticket | LLM calls are failing; answers are degraded | [breaker](incident-playbook.md#llm-breaker) |
| KairosQueueSaturated | ticket | an executor queue is over 90% full | [queue](incident-playbook.md#queue-saturation) |

## Common actions

| Situation | Action |
|---|---|
| A bad model was promoted | `kairos rollback` (restores the champion and its forecasts) |
| A load was blocked | Read the `error` column of `ingest_runs`; fix the source. `--force` only for a deliberate backfill |
| Forecasts look stale | `kairos health`, then `kairos drift-check` |
| Is a run reproducible? | `kairos reproduce <run_id>` (exit 1 if metrics differ) |
| Data lost | [backup and restore](backup-restore.md) |
