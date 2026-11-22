---
id: P1-13
title: Environments: dev, staging, prod config that fails closed
priority: P1
phase: 2
source: PDF P1#13
status: TODO
depends_on: [P0-08]
effort: 1d
adr: none
allowed:
  - src/kairos/config.py
  - .env.example
  - render.yaml
  - NEW config/dev.env.example
  - NEW config/staging.env.example
  - NEW config/prod.env.example
  - NEW tests/unit/test_env_fail_closed.py
tests:
  - .venv/bin/pytest tests/unit/test_env_fail_closed.py -q
verify:
  - .venv/bin/pytest tests/unit/test_env_fail_closed.py -q
---

# P1-13 - Environments: dev, staging, prod config that fails closed

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 1d · Audit source: PDF P1#13

## Why
Dev keys sit in `.env.example`. A forgotten variable could start prod with dev defaults.

## Current state (checked 2026-11-22)
- `config.py:~85-91` blocks the three dev keys when `env=prod`. `env` accepts `dev|test|prod` only; no `staging`.
- Defaults: `llm_provider='fake'`, `cors` none, limiter in memory.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 84,92p src/kairos/config.py
```

## Goal
Add `staging`. In `staging` and `prod` the app refuses to start when: any dev default key is used, `llm_provider == 'fake'` (unless `allow_fake_llm=true`, set only on the free demo host), in-memory limiter/cache with `replicas > 1` declared, no CORS origins, no TLS DSN. A `config/` folder with `dev.env.example`, `staging.env.example`, `prod.env.example` (placeholders only).

## Steps (do them in order)
1. Extend the validator with the rules above (collect all errors in one message).
2. Add the three example files (NEW) and delete real-looking values from `.env.example`.
3. Tests for each rule, one test per failure.

## Do not
- Do not break the Render demo: it sets `allow_fake_llm` explicitly (update `render.yaml` only if needed).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_env_fail_closed.py -q`: each unsafe prod/staging combination raises a clear error listing every problem.

## Verify
`taskctl verify P1-13` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Every rule has a failing-case test.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
