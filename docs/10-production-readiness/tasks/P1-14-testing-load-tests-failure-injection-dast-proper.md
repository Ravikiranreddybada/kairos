---
id: P1-14
title: Testing: load tests, failure injection, DAST, property-based tests on policy math
priority: P1
phase: 2
source: PDF P1#14; MD §6
status: TODO
depends_on: [E-05, P1-12]
effort: 4d
adr: none
allowed:
  - pyproject.toml
  - uv.lock
  - .github/workflows/ci.yml
  - NEW load/locustfile.py
  - NEW tests/integration/test_fault_injection.py
  - NEW tests/unit/test_policy_properties.py
  - NEW docs/06-evaluation/load-and-chaos.md
tests:
  - .venv/bin/pytest tests/unit/test_policy_properties.py -q
  - .venv/bin/pytest tests/integration/test_fault_injection.py -q
verify:
  - .venv/bin/pytest tests/unit/test_policy_properties.py -q
  - .venv/bin/pytest tests/integration/test_fault_injection.py -q
  - test -f load/locustfile.py
  - grep -q hypothesis pyproject.toml
---

# P1-14 - Testing: load tests, failure injection, DAST, property-based tests on policy math

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 4d · Audit source: PDF P1#14; MD §6

## Why
No load, chaos or security tests. Policy math has only example-based tests.

## Current state (checked 2026-11-22)
- Tests: `tests/unit` (6 files), `tests/integration` (5 files). No `tests/perf`, no Hypothesis, no k6/Locust.
- Policy math in `src/kairos/inventory/policy.py` (121 lines), `simulate.py`, `network.py`.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls tests/unit tests/integration
grep -n hypothesis pyproject.toml
```

## Goal
(1) `load/locustfile.py` (NEW) with a mixed workload and a nightly CI job that fails if p95 or error rate exceeds budgets. (2) Fault-injection integration tests: Warehouse raising IOError, LLM returning malformed output or empty content, disk-full on registry write, Redis down. (3) ZAP baseline scan job against a started container. (4) Hypothesis tests: safety stock is monotone in service level, never negative, reorder point is monotone in lead time, pooling never exceeds the sum of separate stocks.

## Steps (do them in order)
1. Add `hypothesis` to the `dev` extra.
2. Write the four test groups. Property tests use bounded strategies to stay fast (`max_examples=50`).
3. Add the nightly CI jobs (load + ZAP) as `schedule` jobs only.
4. Write `docs/06-evaluation/load-and-chaos.md` (NEW) with budgets.

## Do not
- Do not mark flaky tests as skipped; fix the cause or bound the test.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_policy_properties.py -q`: four Hypothesis properties.
- `.venv/bin/pytest tests/integration/test_fault_injection.py -q`: each injected failure returns a safe, documented response, never a crash.

## Verify
`taskctl verify P1-14` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test -f load/locustfile.py`, `grep -q hypothesis pyproject.toml`

## Done when
- Properties and fault tests pass.
- Load job defined with budgets.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
