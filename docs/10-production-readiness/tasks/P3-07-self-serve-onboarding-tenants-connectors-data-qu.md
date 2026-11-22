---
id: P3-07
title: Self-serve onboarding: tenants, connectors, data-quality report
priority: P3
phase: 4
source: PDF P3#7
status: TODO
depends_on: [P0-15, P0-16, P2-11]
effort: 2w
adr: none
allowed:
  - src/kairos/api/main.py
  - src/kairos/api/schemas.py
  - NEW src/kairos/ingest/report.py
  - src/kairos/cli.py
  - NEW tests/integration/test_onboarding.py
tests:
  - .venv/bin/pytest tests/integration/test_onboarding.py -q
verify:
  - .venv/bin/pytest tests/integration/test_onboarding.py -q
---

# P3-07 - Self-serve onboarding: tenants, connectors, data-quality report

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 2w · Audit source: PDF P3#7

## Why
Adding a customer needs engineers.

## Current state (checked 2026-11-22)
- Tenants (P0-15), connectors (P0-16), contracts (P2-11) are separate pieces.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls src/kairos/ingest 2>&1 | head -3
```

## Goal
Admin API and CLI: create tenant, issue first key, register a connector config (secrets by reference), run a dry-run ingest that returns a data-quality report (contract results, quarantine counts, coverage of SKUs/stores/dates, ready-to-train verdict).

## Steps (do them in order)
1. Add `POST /v1/admin/tenants`, `POST /v1/admin/connectors`, `POST /v1/admin/ingest/dry-run`.
2. Add the report builder.
3. Tests: full flow on the CSV connector with the fixtures from P0-16.

## Do not
- Secrets never pass through the API in plain text; use references.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/integration/test_onboarding.py -q`: tenant -> key -> connector -> dry-run report.

## Verify
`taskctl verify P3-07` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Flow test passes.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
