# ADR-0031: Ledger appends run at READ COMMITTED under the advisory lock

**Status:** Accepted. Supersedes the isolation level for audit appends in ADR-0025; the rest of
ADR-0025 stands.

## Context

ADR-0025 appends audit events in a serializable transaction that takes an advisory lock. A
serializable transaction takes its snapshot at its first statement, which is the lock call
itself, before the lock is granted. A writer that waited could therefore read the chain head as it
was before the previous writer committed. Correctness then depended on Postgres detecting the
conflict and on the retry budget lasting under contention.

## Decision

Every ledger write runs at READ COMMITTED and takes `pg_advisory_xact_lock` before its first
read. Each later statement sees what the previous lock holder committed, so the head it reads is
current. Writes are serialised by the lock alone; the retry on deadlock or serialization failure
stays. The hash formula does not change. Each tenant has its own chain (ADR-0029); the lock is
shared by all tenants.

## Consequences

- Waiting writers succeed without conflict aborts.
- Safety now depends on every writer going through `PgDecisionLedger._write`. A future write path
  that skips the lock could fork the chain; `kairos ledger-verify` detects that.
- One lock for all tenants limits ledger write throughput to one transaction at a time. Writes are
  human decisions, so this is acceptable; a per-tenant lock key is the next step if it is not.
- A multi-process stress test is still to be written.

## Alternatives

- Keep serializable and rely on retries: correct only while retries suffice.
- A unique constraint on `prev_hash`: a useful extra guard, but still needs retries and a
  migration; can be added later.
