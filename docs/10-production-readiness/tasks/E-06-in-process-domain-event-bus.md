---
id: E-06
title: In-process domain event bus
priority: P2
phase: 2
source: MD §8 (extra)
status: TODO
depends_on: []
effort: 2d
adr: required: domain events
allowed:
  - NEW src/kairos/events.py
  - src/kairos/bootstrap.py
  - src/kairos/forecasting/pipeline.py
  - src/kairos/decisions/ledger.py
  - src/kairos/anomaly/detector.py
  - src/kairos/config.py
  - NEW src/kairos/webhooks.py
  - NEW tests/unit/test_events.py
  - docs/05-decisions/002[3-9]-*.md
  - docs/05-decisions/003[0-9]-*.md
  - docs/05-decisions/README.md
tests:
  - .venv/bin/pytest tests/unit/test_events.py -q
verify:
  - .venv/bin/pytest tests/unit/test_events.py -q
  - test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23
---

# E-06 - In-process domain event bus

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 2 · Effort 2d · Audit source: MD §8 (extra)

## Why
Promotion, approval and anomaly detection are procedural. Webhooks, notifications and audit sinks need a hook.

## Current state (checked 2026-11-22)
- `forecasting/pipeline.py:225` promotes inside `train`. `decisions/ledger.py` approves in `decide` (`:118`). `anomaly/detector.py` returns results only.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -n 'promote(' src/kairos/forecasting/pipeline.py
sed -n 118,135p src/kairos/decisions/ledger.py
```

## Goal
`EventBus` (publish/subscribe, sync handlers, handler errors isolated and logged) in `src/kairos/events.py`. Events: `ModelPromoted`, `ModelRolledBack`, `ProposalCreated`, `ProposalDecided`, `OutcomeRecorded`, `AnomalyDetected`, `IngestFinished`. Domain code publishes; nothing subscribes by default. Handlers can never change domain outcomes.

## Steps (do them in order)
1. Write ADR. Add one new ADR (next free number in docs/05-decisions/README.md). Never edit an old ADR.
2. Create the bus and event dataclasses. Wire it through `bootstrap.build()` only.
3. Publish from the 5 places listed. Keep behaviour identical.
4. Add an optional webhook subscriber (HMAC-signed POST, bounded retry) behind a setting; off by default.
5. Tests: ordering, handler failure isolation, no event on failed operation.

## Do not
- Tools stay read-only: a handler must not write the ledger.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_events.py -q`: publish, isolation, no event on failure, webhook signature.

## Verify
`taskctl verify E-06` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `test "$(ls docs/05-decisions/*.md | wc -l)" -gt 23`

## Done when
- Events published from all 5 places.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
