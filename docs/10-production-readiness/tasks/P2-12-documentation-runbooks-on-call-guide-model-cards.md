---
id: P2-12
title: Documentation: runbooks, on-call guide, model cards, data dictionary
priority: P2
phase: 3
source: PDF P2 Platform#3
status: TODO
depends_on: [P1-05]
effort: 3d
adr: none
allowed:
  - NEW docs/07-runbooks/on-call.md
  - NEW docs/06-evaluation/model-card.md
  - NEW docs/03-system-design/data-dictionary.md
  - docs/README.md
  - NEW tests/unit/test_data_dictionary.py
tests:
  - .venv/bin/pytest tests/unit/test_data_dictionary.py -q
verify:
  - .venv/bin/pytest tests/unit/test_data_dictionary.py -q
  - ! grep -n 'TBD' docs/07-runbooks/on-call.md docs/06-evaluation/model-card.md docs/03-system-design/data-dictionary.md
---

# P2-12 - Documentation: runbooks, on-call guide, model cards, data dictionary

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 3d · Audit source: PDF P2 Platform#3

## Why
PARTIAL: `docs/07-runbooks/` has deployment, incident and local-dev. Missing: on-call guide, model cards, data dictionary.

## Current state (checked 2026-11-22)
- `docs/07-runbooks/deployment.md`, `incident-playbook.md`, `local-dev.md` exist. `docs/03-system-design/data-model-and-flow.md` exists.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
ls docs/07-runbooks docs/03-system-design
```

## Goal
NEW: `docs/07-runbooks/on-call.md`, `docs/06-evaluation/model-card.md` (generated numbers from the real `kairos train` output), `docs/03-system-design/data-dictionary.md` (every table and column with type, unit, owner, source, PII flag). A test checks the dictionary lists every table in `warehouse.TABLES` and every column.

## Steps (do them in order)
1. Write the three documents from the actual code and a real run. Do not invent numbers.
2. Write `tests/unit/test_data_dictionary.py` (NEW) that diffs the dictionary against the schema.

## Do not
- No placeholder text like TBD.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_data_dictionary.py -q`: dictionary covers every table and column.

## Verify
`taskctl verify P2-12` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `! grep -n 'TBD' docs/07-runbooks/on-call.md docs/06-evaluation/model-card.md docs/03-system-design/data-dictionary.md`

## Done when
- Numbers in the model card match the run output in evidence.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
