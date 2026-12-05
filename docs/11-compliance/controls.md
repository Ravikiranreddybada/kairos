# Compliance readiness controls

Kairos is not certified. This document maps implemented readiness evidence:

| Area | Evidence |
| --- | --- |
| Access control | scoped, hashed API keys and tenant RLS (ADR-0029) |
| Change management | signed CI artifacts and dependency scanning |
| Auditability | hash-chained decision ledger and signed audit export |
| Encryption | TLS ingress, S3 server-side encryption and encrypted backups |
| Availability | alerts, runbooks, backups and restore drill |
| Data residency | tenant region must agree with artifact storage region |
