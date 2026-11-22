# ADR-0025: Shared state stores (ledger, memory, model registry)

Status: Accepted · Date: 2026-11-22 · Extends ADR-0021, ADR-0023, ADR-0024

## Context

The decision ledger and agent memory are SQLite files. The model registry is a local
folder. A second replica or a redeploy loses or splits this state. Two replicas appending
to the audit hash chain can read the same `prev_hash` and fork it.

## Decision

* Seams in `data/stores.py`: `LedgerStore`, `MemoryStore`, `ArtifactStore`. Local
  implementations (SQLite, in-memory, local disk) stay the default.
* `PgDecisionLedger` and `PgMemory` subclass the local classes. All SQL goes through two
  hooks (`_tx`, `_read`). The Postgres ledger takes `pg_advisory_xact_lock` at the start of
  every write transaction, so appends and decisions are serialised across replicas. The
  hash formula is unchanged: existing chains still verify.
* `S3ArtifactStore` (boto3, `prod` extra). `Registry` keeps the local disk as a working
  copy; with a store, S3 is the source of truth (`champion.json`, `runs/<id>/*`). Runs are
  immutable (`FileExistsError` on a second save). The manifest is uploaded last.
* Settings: `ledger_backend`, `memory_backend` (`local|postgres`), `artifact_backend`
  (`local|s3`). `bootstrap.open_ledger/open_memory` and `registry.open_registry` are the
  only factories.

## Consequences

* One global advisory lock limits ledger writes to one at a time. Human decisions are rare.
* `champion.json` in S3 is a read-modify-write; two simultaneous promotions are not
  serialised (training is already single-flight via the train lock; see E-02).
