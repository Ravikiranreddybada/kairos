---
id: E-14
title: Ledger concurrent-append correctness under Postgres
priority: P0
phase: 1
source: MD §1 (extra)
status: DONE
depends_on: [P0-02]
adr: none
files:
  - src/kairos/decisions/pg_ledger.py
  - src/kairos/cli.py
  - src/kairos/observability.py
---

# E-14 - Ledger concurrent-append correctness under Postgres

> Priority P0 · Phase 1 · Source: MD §1 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
MD audit: the hash chain forks if two replicas append at once. P0-02 adds the Postgres ledger; this task proves the fix with a hard test and a verifier job.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `ledger.py:74-82` `_append` reads the last hash then inserts (not atomic across processes).
- `ledger.py:84` `verify_chain()` exists and `/v1/decisions/audit/verify` exposes it (`api/main.py:227`).

## Goal
Ledger appends stay a single valid chain under concurrent writers on Postgres. A verifier command (`kairos ledger-verify`) exits non-zero on a broken chain and sets the `ledger_chain_valid` gauge.

## Build steps
1. Review the append transaction in `pg_ledger.py` (isolation, locking, sequence) and fix ordering gaps.
2. Add the `kairos ledger-verify` command and the gauge.

## Constraints
- Do not change the hash formula.

## Done when
- Any ordering problem found in `pg_ledger.py` is fixed.
- `kairos ledger-verify` exits non-zero on a broken chain and sets `ledger_chain_valid`.

## Deferred (not required to finish this task)
- Multi-process stress test (4 x 50 appends) against Postgres.

## Notes
Built 2026-11-29.
- Found: SERIALIZABLE took its snapshot before the advisory-lock wait. Now READ COMMITTED with the lock first (ADR-0031). Hash formula unchanged. Corrupt event data reports a broken chain.
- `kairos ledger-verify` checks every tenant, exits 1 when broken, sets `kairos_ledger_chain_valid`.
- One-off check on a throwaway Postgres: 10 threads, 200 events in two tenant chains stayed valid; an altered row was detected (exit 1).
- NOT RUN: multi-process stress test.
