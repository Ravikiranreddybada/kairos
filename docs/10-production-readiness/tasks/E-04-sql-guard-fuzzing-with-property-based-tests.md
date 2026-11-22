---
id: E-04
title: SQL guard fuzzing with property-based tests
priority: P1
phase: 2
source: MD §5 (extra)
status: DONE
depends_on: []
effort: 1.5d
adr: none
allowed:
  - src/kairos/agent/sql_guard.py
  - NEW tests/unit/test_sql_guard_fuzz.py
  - NEW tests/data/sql_attacks.txt
  - pyproject.toml
tests:
  - .venv/bin/pytest tests/unit/test_sql_guard_fuzz.py -q
verify:
  - .venv/bin/pytest tests/unit/test_sql_guard_fuzz.py -q
  - test $(wc -l < tests/data/sql_attacks.txt) -ge 80
  - .venv/bin/kairos eval --gate
---

# E-04 - SQL guard fuzzing with property-based tests

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1.5d · Audit source: MD §5 (extra)

## Why
The guard parses with sqlglot, but DuckDB syntax that sqlglot cannot parse may slip through or be mis-parsed.

## Current state (checked 2026-11-22)
- `src/kairos/agent/sql_guard.py:56 guard(sql, max_rows)` (103 lines). Engine runs with external access off (`warehouse.py` SANDBOX_CONFIG). Existing guard tests: check `tests/unit/test_llm_safety.py`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,103p src/kairos/agent/sql_guard.py
grep -n 'guard' tests -r | head
```

## Goal
A Hypothesis suite: generated SELECT queries pass; generated dangerous statements (DDL, DML, `COPY`, `ATTACH`, `INSTALL`, `LOAD`, `PRAGMA`, `read_csv`/`read_parquet`/`glob`, multi-statement, comment tricks, Unicode tricks, `;` inside strings) are all rejected. A corpus file of known DuckDB-specific bypass attempts. Any guard bug found is fixed in `sql_guard.py`.

## Steps (do them in order)
1. Write the strategies and the corpus (`tests/data/sql_attacks.txt`, NEW, 80+ lines).
2. Run. For each failure fix the guard (parse-based, never regex; invariant 5).
3. Add a test that the sandboxed engine itself rejects `read_csv('/etc/passwd')` even if the guard were bypassed.

## Do not
- Do not validate SQL with regex.
- Do not turn external access on.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_sql_guard_fuzz.py -q`: property tests + 80 corpus lines + engine-level sandbox check.

## Verify
`taskctl verify E-04` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test $(wc -l < tests/data/sql_attacks.txt) -ge 80`, `.venv/bin/kairos eval --gate`

## Done when
- All attacks rejected.
- Eval security rate still 1.0.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit: NOT RUN (the task commit is created immediately after this evidence block)
taskctl red:    Red check ok: the new tests fail before the change. Now write the code.
taskctl verify: VERIFY PASSED -> docs/10-production-readiness/evidence/E-04.evidence.json
git diff --stat base..HEAD: 10 files changed, 230 insertions(+), 6 deletions(-)
```
