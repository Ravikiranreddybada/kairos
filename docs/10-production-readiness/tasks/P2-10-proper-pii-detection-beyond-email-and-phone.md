---
id: P2-10
title: Proper PII detection beyond email and phone
priority: P2
phase: 3
source: PDF P2 Platform#1
status: DONE
depends_on: []
adr: none
files:
  - NEW src/kairos/llm/pii.py
  - src/kairos/llm/guardrails.py
  - pyproject.toml
  - uv.lock
---

# P2-10 - Proper PII detection beyond email and phone

> Priority P2 · Phase 3 · Source: PDF P2 Platform#1  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
PARTIAL: `redact_pii` handles email and phone with regex only.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `llm/guardrails.py:30-31` `_EMAIL`, `_PHONE`; `:40-41 redact_pii`. Used before logging and caching (docstring `:6`).

## Goal
A `PiiDetector` interface. Default: rule-based (emails, phones, IBAN, credit card with Luhn, national-ID patterns, API-key shapes, IPs). Optional Presidio adapter (names, addresses) as an extra.

## Build steps
1. Add `src/kairos/llm/pii.py` (NEW). Keep `redact_pii()` as the entry point.
2. Optionally add the Presidio adapter.

## Libraries
Optional extra: `presidio-analyzer`.

## Constraints
- Do not redact SKU, store, supplier ids or dates (`_IDLIKE` guards numbers in grounding).

## Done when
- `PiiDetector` with the rule-based default sits behind `redact_pii()`; SKU, store, supplier ids and dates are not redacted.

## Deferred (not required to finish this task)
- Labelled PII set with precision/recall thresholds.

## Notes
Added rule-based PiiDetector behind the existing entry point for email, phone,
IBAN, Luhn-validated cards, IPs and API-key shapes. SKU/store/supplier IDs and
dates are protected from redaction. NOT RUN: labelled precision/recall set.
