---
id: P3-07
title: Self-serve onboarding: tenants, connectors, data-quality report
priority: P3
phase: 4
source: PDF P3#7
status: DONE
depends_on: [P0-15, P0-16, P2-11]
adr: none
files:
  - src/kairos/api/main.py
  - src/kairos/api/schemas.py
  - NEW src/kairos/ingest/report.py
  - src/kairos/cli.py
---

# P3-07 - Self-serve onboarding: tenants, connectors, data-quality report

> Priority P3 · Phase 4 · Source: PDF P3#7  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Adding a customer needs engineers.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- Tenants (P0-15), connectors (P0-16), contracts (P2-11) are separate pieces.

## Goal
Admin API and CLI: create tenant, issue first key, register a connector config (secrets by reference), run a dry-run ingest that returns a data-quality report (contract results, quarantine counts, coverage of SKUs/stores/dates, ready-to-train verdict).

## Build steps
1. Add `POST /v1/admin/tenants`, `POST /v1/admin/connectors`, `POST /v1/admin/ingest/dry-run`.
2. Add the report builder.

## Constraints
- Secrets never pass through the API in plain text; use references.

## Done when
- Admin API and CLI create a tenant, issue a key, register a connector and return a dry-run quality report.

## Deferred (not required to finish this task)
- End-to-end flow test.

## Notes
Added authenticated admin tenant, connector and dry-run report endpoints. Connector credentials are accepted only as secret references.
