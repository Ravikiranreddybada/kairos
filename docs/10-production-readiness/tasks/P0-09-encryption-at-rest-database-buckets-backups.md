---
id: P0-09
title: Encryption at rest (database, buckets, backups)
priority: P0
phase: 1
source: PDF P0#9
status: DONE
depends_on: [P0-01, P0-02]
effort: 2d
adr: none
allowed:
  - src/kairos/config.py
  - src/kairos/cli.py
  - src/kairos/forecasting/s3_store.py
  - NEW docs/07-runbooks/encryption-at-rest.md
  - NEW tests/unit/test_encryption_config.py
tests:
  - .venv/bin/pytest tests/unit/test_encryption_config.py -q
verify:
  - .venv/bin/pytest tests/unit/test_encryption_config.py -q
  - grep -q 'doctor' src/kairos/cli.py
---

# P0-09 - Encryption at rest (database, buckets, backups)

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 2d · Audit source: PDF P0#9

## Why
DuckDB and SQLite files are plain on disk. Audit ledger and models must be encrypted.

## Current state (checked 2026-11-22)
- No encryption setting anywhere. `grep -rn 'sslmode\|encrypt\|kms' src infra` returns nothing (check).
- Postgres and S3 backends arrive in P0-01 and P0-02.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -rni 'sslmode\|encrypt\|kms' src infra docker-compose*.yml | head
```

## Goal
Production mode refuses to start unless the database DSN requires TLS (`sslmode=verify-full` or `require`) and the artifact store config says server-side encryption (SSE-KMS). A `kairos doctor` command prints a pass/fail list. A runbook explains managed-DB disk encryption and KMS key setup (cloud-neutral).

## Steps (do them in order)
1. Add `Settings` validator: when `env == 'prod'` and a Postgres DSN is set, it must contain `sslmode=verify-full` or `sslmode=require`. When `artifact_backend == 's3'`, `s3_sse` must be `aws:kms` or `AES256`.
2. Pass SSE parameters in `S3ArtifactStore` uploads.
3. Add `kairos doctor` to `cli.py`: prints each check and exits 1 on any failure.
4. Write `docs/07-runbooks/encryption-at-rest.md` (NEW): what is encrypted, who owns keys, rotation, how to verify.
5. Tests for the validator and for `doctor` exit codes.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not weaken the existing dev-key validator.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_encryption_config.py -q`: prod + non-TLS DSN raises; prod + s3 without SSE raises; `doctor` exit codes.

## Verify
`taskctl verify P0-09` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'doctor' src/kairos/cli.py`

## Done when
- Prod config without TLS/SSE cannot start.
- Runbook exists.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
