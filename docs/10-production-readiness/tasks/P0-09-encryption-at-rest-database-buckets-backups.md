---
id: P0-09
title: Encryption at rest (database, buckets, backups)
priority: P0
phase: 1
source: PDF P0#9
status: DONE
depends_on: [P0-01, P0-02]
adr: none
files:
  - src/kairos/config.py
  - src/kairos/cli.py
  - src/kairos/forecasting/s3_store.py
  - NEW docs/07-runbooks/encryption-at-rest.md
---

# P0-09 - Encryption at rest (database, buckets, backups)

> Priority P0 · Phase 1 · Source: PDF P0#9  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
DuckDB and SQLite files are plain on disk. Audit ledger and models must be encrypted.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- No encryption setting anywhere. `grep -rn 'sslmode\|encrypt\|kms' src infra` returns nothing (check).
- Postgres and S3 backends arrive in P0-01 and P0-02.

## Goal
Production mode refuses to start unless the database DSN requires TLS (`sslmode=verify-full` or `require`) and the artifact store config says server-side encryption (SSE-KMS). A `kairos doctor` command prints a pass/fail list. A runbook explains managed-DB disk encryption and KMS key setup (cloud-neutral).

## Build steps
1. Add `Settings` validator: when `env == 'prod'` and a Postgres DSN is set, it must contain `sslmode=verify-full` or `sslmode=require`. When `artifact_backend == 's3'`, `s3_sse` must be `aws:kms` or `AES256`.
2. Pass SSE parameters in `S3ArtifactStore` uploads.
3. Add `kairos doctor` to `cli.py`: prints each check and exits 1 on any failure.
4. Write `docs/07-runbooks/encryption-at-rest.md` (NEW): what is encrypted, who owns keys, rotation, how to verify.

## Constraints
- Do not weaken the existing dev-key validator.

## Done when
- Prod config without TLS or SSE cannot start.
- `kairos doctor` exists.
- Runbook written.

## Deferred (not required to finish this task)
- Config and `doctor` exit-code tests.
- Creating real KMS keys and enabling disk encryption on a managed database.

## Notes
Built 2026-11-29.
- Prod refuses a DSN without `sslmode=require|verify-full` and an S3 registry without `s3_sse`; S3 uploads send SSE (and the KMS key id).
- `kairos doctor`; runbook `docs/07-runbooks/encryption-at-rest.md`.
- One-off checks: doctor against local, Postgres and MinIO (SSE-S3 header present).
- NOT RUN: config/doctor tests, real KMS keys, SSE-KMS upload, managed disk encryption.
