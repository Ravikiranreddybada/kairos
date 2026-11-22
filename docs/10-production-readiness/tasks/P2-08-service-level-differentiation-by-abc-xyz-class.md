---
id: P2-08
title: Service-level differentiation by ABC/XYZ class
priority: P2
phase: 3
source: PDF P2 Inventory#2
status: TODO
depends_on: []
effort: 2d
adr: none
allowed:
  - src/kairos/forecasting/segmentation.py
  - src/kairos/forecasting/service.py
  - src/kairos/config.py
  - src/kairos/api/schemas.py
  - NEW tests/unit/test_abc_xyz.py
tests:
  - .venv/bin/pytest tests/unit/test_abc_xyz.py -q
verify:
  - .venv/bin/pytest tests/unit/test_abc_xyz.py -q
  - .venv/bin/kairos eval --gate
---

# P2-08 - Service-level differentiation by ABC/XYZ class

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 3 · Effort 2d · Audit source: PDF P2 Inventory#2

## Why
PARTIAL: demand pattern segments (ADI/CV², smooth/erratic/intermittent/lumpy) exist. There is no ABC value class and no per-class target service level.

## Current state (checked 2026-11-22)
- `forecasting/segmentation.py:1-30` ADI 1.32 / CV² 0.49 classes. `PolicyRequest.service_level` default 0.95 (`api/schemas.py:32`).
- `reorder_worklist(..., service_level=0.95)` (`service.py:258`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,66p src/kairos/forecasting/segmentation.py
sed -n 29,40p src/kairos/api/schemas.py
```

## Goal
ABC class from cumulative revenue share (A 80%, B 15%, C 5%), XYZ from CV of demand. A config table maps class to target service level (A/X 0.98 ... C/Z 0.90). Policy uses the class target when the caller does not pass one. The class and target appear in the explanation.

## Steps (do them in order)
1. Add `abc_xyz()` in `segmentation.py` (data-driven, never generator labels).
2. Add `Settings.service_level_matrix`.
3. Use it in policy resolution.
4. Tests: class boundaries on a fixture; explicit caller value wins; target appears in output.

## Do not
- Do not use generator labels (invariant 3).
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_abc_xyz.py -q`: class boundaries, matrix lookup, caller override.

## Verify
`taskctl verify P2-08` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/kairos eval --gate`

## Done when
- Eval gate unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
