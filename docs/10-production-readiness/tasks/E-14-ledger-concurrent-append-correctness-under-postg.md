---
id: E-14
title: Ledger concurrent-append correctness under Postgres
priority: P0
phase: 1
source: MD §1 (extra)
status: TODO
depends_on: [P0-02]
effort: 1d
adr: none
allowed:
  - src/kairos/decisions/pg_ledger.py
  - src/kairos/cli.py
  - src/kairos/observability.py
  - NEW tests/service/test_ledger_concurrency.py
tests:
  - .venv/bin/pytest -m service tests/service/test_ledger_concurrency.py -q
verify:
  - .venv/bin/pytest -m service tests/service/test_ledger_concurrency.py -q
  - grep -q 'ledger-verify' src/kairos/cli.py
---

# E-14 - Ledger concurrent-append correctness under Postgres

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P0 · Phase 1 · Effort 1d · Audit source: MD §1 (extra)

## Why
MD audit: the hash chain forks if two replicas append at once. P0-02 adds the Postgres ledger; this task proves the fix with a hard test and a verifier job.

## Current state (checked 2026-11-22)
- `ledger.py:74-82` `_append` reads the last hash then inserts (not atomic across processes).
- `ledger.py:84` `verify_chain()` exists and `/v1/decisions/audit/verify` exposes it (`api/main.py:227`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 74,96p src/kairos/decisions/ledger.py
```

## Goal
A stress test: 4 processes x 50 appends against Postgres leave `verify_chain()` valid with 200 sequential rows and no gaps. A periodic verifier (`kairos ledger-verify`) exits non-zero on a broken chain and sets the `ledger_chain_valid` gauge.

## Steps (do them in order)
1. Write the multi-process test (`multiprocessing`, real Postgres).
2. Fix any ordering issue found in `pg_ledger.py`.
3. Add the `kairos ledger-verify` command.

## Do not
- Do not change the hash formula.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest -m service tests/service/test_ledger_concurrency.py -q`: 4 processes x 50 appends: chain valid, 200 rows, no gaps.

## Verify
`taskctl verify E-14` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'ledger-verify' src/kairos/cli.py`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Stress test passes on 3 repeated runs.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
