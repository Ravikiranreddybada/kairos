---
id: P3-02
title: Multivariate anomaly detection across demand, price, promo and supply
priority: P3
phase: 4
source: PDF P3#2
status: TODO
depends_on: [P2-04]
effort: 1w
adr: none
allowed:
  - src/kairos/anomaly/detector.py
  - src/kairos/agent/tools.py
  - src/kairos/mcp_server/server.py
  - src/kairos/evals/golden.jsonl
  - src/kairos/llm/client.py
  - NEW tests/unit/test_joint_anomaly.py
tests:
  - .venv/bin/pytest tests/unit/test_joint_anomaly.py -q
verify:
  - .venv/bin/pytest tests/unit/test_joint_anomaly.py -q
  - .venv/bin/kairos eval --gate
---

# P3-02 - Multivariate anomaly detection across demand, price, promo and supply

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P3 · Phase 4 · Effort 1w · Audit source: PDF P3#2

## Why
The detector is univariate: robust residuals per series. Joint shifts are invisible.

## Current state (checked 2026-11-22)
- `anomaly/detector.py` (86 lines): rolling median x weekday factor, robust z; known causes attributed (promo, festival, stockout).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,86p src/kairos/anomaly/detector.py
```

## Goal
A joint detector (robust Mahalanobis on standardised residuals of demand, price, promo flag effect, on-hand ratio). Output stays explainable: top contributing variables with signed z-scores. Evaluate on injected joint anomalies; F1 >= 0.6 (M3 target) and false-positive rate on clean data under a stated limit.

## Steps (do them in order)
1. Implement `detect_joint` beside `detect`.
2. Add injected-anomaly fixture and metrics test.
3. Expose through a new tool in `agent/tools.py::TOOLS` AND mirror it in `mcp_server/server.py` (invariant 7), with golden cases.

## Do not
- Tools stay read-only.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_joint_anomaly.py -q`: F1 on injected joint shifts; FP rate on clean data; explanation lists contributors.

## Verify
`taskctl verify P3-02` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/kairos eval --gate`

## Done when
- Eval gate green with new golden cases.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
