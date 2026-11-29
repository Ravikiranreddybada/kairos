---
id: E-04
title: SQL guard fuzzing with property-based tests
priority: P1
phase: 2
source: MD §5 (extra)
status: DEFERRED
depends_on: []
adr: none
files:
  - src/kairos/agent/sql_guard.py
  - pyproject.toml
---

# E-04 - SQL guard fuzzing with property-based tests

> Priority P1 · Phase 2 · Source: MD §5 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

**DEFERRED.** Not part of the build path. See [deferred work](../11-deferred.md).

## Why
The guard parses with sqlglot, but DuckDB syntax that sqlglot cannot parse may slip through or be mis-parsed.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/agent/sql_guard.py:56 guard(sql, max_rows)` (103 lines). Engine runs with external access off (`warehouse.py` SANDBOX_CONFIG). Existing guard tests: check `tests/unit/test_llm_safety.py`.

## Goal
A Hypothesis suite: generated SELECT queries pass; generated dangerous statements (DDL, DML, `COPY`, `ATTACH`, `INSTALL`, `LOAD`, `PRAGMA`, `read_csv`/`read_parquet`/`glob`, multi-statement, comment tricks, Unicode tricks, `;` inside strings) are all rejected. A corpus file of known DuckDB-specific bypass attempts. Any guard bug found is fixed in `sql_guard.py`.

## Build steps
1. Run. For each failure fix the guard (parse-based, never regex; invariant 5).

## Constraints
- Do not validate SQL with regex.
- Do not turn external access on.

## Done when
- Attack corpus and Hypothesis suite exist; any guard bug found is fixed.

## Deferred (not required to finish this task)
- The whole task is testing.

## Notes
_Decisions taken, files touched, anything NOT RUN._
