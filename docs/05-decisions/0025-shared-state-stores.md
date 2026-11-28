# ADR-0025: Shared state stores behind local-compatible seams

**Status:** Accepted

## Context

The SQLite decision ledger and conversation memory, and the filesystem model registry, split or
disappear when Kairos runs more than one replica. The defaults must remain lightweight and offline
for development and CI, while production needs durable shared state.

## Decision

Define structural `LedgerStore`, `MemoryStore`, and `ArtifactStore` contracts without changing their
public operations. SQLite and the local filesystem remain the defaults. Production may select
PostgreSQL ledger and memory implementations and an S3-compatible artifact store through `Settings`
at the composition root.

PostgreSQL audit appends take a transaction-scoped advisory lock inside a serializable transaction
and retry serialization failures. This preserves a single hash-chain head across concurrent writers.
Model run objects are immutable; only the small champion pointer is replaceable.

## Consequences

- API replicas share decisions, memory, and model artifacts without session affinity.
- Default tests and local development remain offline and require no services.
- PostgreSQL, S3 credentials, and `boto3` remain optional production dependencies.
- Operators must migrate PostgreSQL and provision the S3 bucket before selecting shared backends.
- The S3 champion pointer is atomic per object, but coordinated promotion policy remains an
  application responsibility.

## Alternatives

- Shared volumes retain filesystem coupling and do not solve SQLite concurrent writers.
- Making PostgreSQL and S3 mandatory would make local development and the deterministic CI gate
  depend on external services.
- Replacing the registry with a vendor-specific model platform now would add more operational scope
  than the required durable artifact seam.
