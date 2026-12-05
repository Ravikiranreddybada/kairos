---
id: P3-08
title: Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency
priority: P3
phase: 4
source: PDF P3#8
status: DONE
depends_on: [P0-09, P0-15, P1-05, P1-08]
adr: none
files:
  - NEW docs/11-compliance/controls.md
  - NEW src/kairos/ops/audit_export.py
  - src/kairos/cli.py
  - src/kairos/config.py
---

# P3-08 - Compliance posture: SOC 2 and ISO 27001 readiness, audit exports, data residency

> Priority P3 · Phase 4 · Source: PDF P3#8  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Enterprise buyers ask for evidence.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- Audit chain exists (`ledger.verify_chain`). Controls are not mapped anywhere.

## Goal
Audit export (`kairos audit-export --from --to`) with a signed manifest, and a data-residency setting (region per tenant) enforced for storage config.

## Build steps
1. Implement the audit export and signature check.
2. Add the residency setting and enforce it.

## Constraints
- Do not claim certification. Say 'readiness'.

## Done when
- `kairos audit-export` writes a signed manifest; the data-residency setting is enforced for storage config.

## Deferred (not required to finish this task)
- SOC 2 / ISO 27001 control matrix and its link test.
- Any auditor or certification work.

## Notes
Added readiness controls documentation, signed audit export CLI and tenant storage-region enforcement. No certification is claimed.
