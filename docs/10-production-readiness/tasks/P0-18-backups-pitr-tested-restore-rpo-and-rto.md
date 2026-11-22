---
id: P0-18
title: Backups, PITR, tested restore, RPO and RTO
priority: P0
phase: 1
source: PDF P0#18; MD §7
status: TODO
depends_on: [P0-01, P0-02]
effort: 3d
adr: none
allowed:
  - src/kairos/cli.py
  - NEW src/kairos/ops/__init__.py
  - NEW src/kairos/ops/backup.py
  - NEW infra/k8s/backup-cronjob.yaml
  - NEW docs/07-runbooks/backup-restore.md
  - NEW tests/unit/test_backup_restore.py
tests:
  - .venv/bin/pytest tests/unit/test_backup_restore.py -q
verify:
  - .venv/bin/pytest tests/unit/test_backup_restore.py -q
  - test -f docs/07-runbooks/backup-restore.md
  - .venv/bin/python -c "import yaml;list(yaml.safe_load_all(open('infra/k8s/backup-cronjob.yaml')))"
---

# P0-18 - Backups, PITR, tested restore, RPO and RTO

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 3d · Audit source: PDF P0#18; MD §7

## Why
A disk failure loses the training history and the audit trail. The audit ledger is a compliance record.

## Current state (checked 2026-11-22)
- No backup code or runbook. State: `var/warehouse.duckdb`, `var/decisions.sqlite`, `var/memory.sqlite`, `var/registry/` (check `ls var`).
- `docs/07-runbooks/incident-playbook.md` exists. Check it for backup text.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls var
grep -ni 'backup\|restore\|RPO\|RTO' -r docs/07-runbooks | head
```

## Goal
Define RPO 15 min and RTO 1 h for the ledger (Postgres WAL archiving / managed PITR) and RPO 24 h for models. Provide `kairos backup` and `kairos restore` for the local/default backends, a scheduled K8s CronJob for Postgres dumps to object storage (encrypted), a restore drill script, and a runbook. A test restores a backup into an empty directory and `verify_chain()` is valid.

## Steps (do them in order)
1. Add `kairos backup --out DIR` and `kairos restore DIR` (default backends: copy DuckDB checkpoint, SQLite via the online backup API, registry tree; write a manifest with sha256 of each file).
2. Restore verifies sha256 and refuses on mismatch.
3. Add `infra/k8s/backup-cronjob.yaml` (NEW) for Postgres `pg_dump` to an S3 bucket with SSE. Placeholders only.
4. Write `docs/07-runbooks/backup-restore.md` (NEW): RPO/RTO, schedule, drill steps, who runs it, how to verify.
5. Tests: backup then restore into a temp dir gives an identical ledger hash and a valid chain; a corrupted file is refused.

## Do not
- Do not copy a live SQLite file with `cp` (use the backup API).
- Do not store credentials in the CronJob manifest.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_backup_restore.py -q`: round trip keeps the ledger chain valid; corrupt file refused.

## Verify
`taskctl verify P0-18` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test -f docs/07-runbooks/backup-restore.md`, `.venv/bin/python -c "import yaml;list(yaml.safe_load_all(open('infra/k8s/backup-cronjob.yaml')))"`

## Done when
- Restore drill passes in the test.
- Runbook has RPO/RTO numbers.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
