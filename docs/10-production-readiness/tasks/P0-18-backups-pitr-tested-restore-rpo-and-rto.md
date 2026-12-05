---
id: P0-18
title: Backups, PITR, tested restore, RPO and RTO
priority: P0
phase: 1
source: PDF P0#18; MD §7
status: DONE
depends_on: [P0-01, P0-02]
adr: none
files:
  - src/kairos/cli.py
  - NEW src/kairos/ops/__init__.py
  - NEW src/kairos/ops/backup.py
  - NEW infra/k8s/backup-cronjob.yaml
  - NEW docs/07-runbooks/backup-restore.md
---

# P0-18 - Backups, PITR, tested restore, RPO and RTO

> Priority P0 · Phase 1 · Source: PDF P0#18; MD §7  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
A disk failure loses the training history and the audit trail. The audit ledger is a compliance record.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- No backup code or runbook. State: `var/warehouse.duckdb`, `var/decisions.sqlite`, `var/memory.sqlite`, `var/registry/` (check `ls var`).
- `docs/07-runbooks/incident-playbook.md` exists. Check it for backup text.

## Goal
Define RPO 15 min and RTO 1 h for the ledger (Postgres WAL archiving / managed PITR) and RPO 24 h for models. Provide `kairos backup` and `kairos restore` for the local/default backends, a scheduled K8s CronJob for Postgres dumps to object storage (encrypted), a restore drill script, and a runbook. Restoring into an empty directory yields a ledger on which `verify_chain()` is valid.

## Build steps
1. Add `kairos backup --out DIR` and `kairos restore DIR` (default backends: copy DuckDB checkpoint, SQLite via the online backup API, registry tree; write a manifest with sha256 of each file).
2. Restore verifies sha256 and refuses on mismatch.
3. Add `infra/k8s/backup-cronjob.yaml` (NEW) for Postgres `pg_dump` to an S3 bucket with SSE. Placeholders only.
4. Write `docs/07-runbooks/backup-restore.md` (NEW): RPO/RTO, schedule, drill steps, who runs it, how to verify.

## Constraints
- Do not copy a live SQLite file with `cp` (use the backup API).
- Do not store credentials in the CronJob manifest.

## Done when
- `kairos backup` and `kairos restore` work with sha256 checks.
- CronJob manifest and runbook (RPO/RTO) written.

## Deferred (not required to finish this task)
- Backup-restore tests.
- Restore drill on real infrastructure.

## Notes
Built 2026-11-29.
- `kairos backup` / `restore` with sha256 manifest, empty-target and path checks, ledger verification; `scripts/restore_drill.sh`; `infra/k8s/backup-cronjob.yaml`; runbook `docs/07-runbooks/backup-restore.md` (RPO/RTO).
- One-off checks: local drill passed; tampered and non-empty restores refused; on throwaway Postgres a `BYPASSRLS` dump restored with valid chains and the app role's dump failed as intended.
- NOT RUN: CronJob on a cluster, upload step, PITR restore on real infrastructure.
