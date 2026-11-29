---
id: P1-14
title: Testing: load tests, failure injection, DAST, property-based tests on policy math
priority: P1
phase: 2
source: PDF P1#14; MD §6
status: DEFERRED
depends_on: [E-05, P1-12]
adr: none
files:
  - pyproject.toml
  - .github/workflows/ci.yml
  - NEW load/locustfile.py
  - NEW docs/06-evaluation/load-and-chaos.md
---

# P1-14 - Testing: load tests, failure injection, DAST, property-based tests on policy math

> Priority P1 · Phase 2 · Source: PDF P1#14; MD §6  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

**DEFERRED.** Not part of the build path. See [deferred work](../11-deferred.md).

## Why
No load, chaos or security tests. Policy math has only example-based tests.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- Tests: `tests/unit` (6 files), `tests/integration` (5 files). No `tests/perf`, no Hypothesis, no k6/Locust.
- Policy math in `src/kairos/inventory/policy.py` (121 lines), `simulate.py`, `network.py`.

## Goal
(1) `load/locustfile.py` (NEW) with a mixed workload and a nightly CI job that fails if p95 or error rate exceeds budgets. (2) Fault-injection integration tests: Warehouse raising IOError, LLM returning malformed output or empty content, disk-full on registry write, Redis down. (3) ZAP baseline scan job against a started container. (4) Hypothesis tests: safety stock is monotone in service level, never negative, reorder point is monotone in lead time, pooling never exceeds the sum of separate stocks.

## Build steps
1. Add `hypothesis` to the `dev` extra.
2. Add the nightly CI jobs (load + ZAP) as `schedule` jobs only.
3. Write `docs/06-evaluation/load-and-chaos.md` (NEW) with budgets.

## Done when
- Load file, fault tests, property tests and nightly jobs exist.

## Deferred (not required to finish this task)
- The whole task is testing.

## Notes
_Decisions taken, files touched, anything NOT RUN._
