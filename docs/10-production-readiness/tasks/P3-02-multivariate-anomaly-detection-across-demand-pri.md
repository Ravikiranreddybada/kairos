---
id: P3-02
title: Multivariate anomaly detection across demand, price, promo and supply
priority: P3
phase: 4
source: PDF P3#2
status: DONE
depends_on: [P2-04]
adr: none
files:
  - src/kairos/anomaly/detector.py
  - src/kairos/agent/tools.py
  - src/kairos/mcp_server/server.py
  - src/kairos/evals/golden.jsonl
  - src/kairos/llm/client.py
---

# P3-02 - Multivariate anomaly detection across demand, price, promo and supply

> Priority P3 · Phase 4 · Source: PDF P3#2  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
The detector is univariate: robust residuals per series. Joint shifts are invisible.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `anomaly/detector.py` (86 lines): rolling median x weekday factor, robust z; known causes attributed (promo, festival, stockout).

## Goal
A joint detector (robust Mahalanobis on standardised residuals of demand, price, promo effect, on-hand ratio). Output stays explainable: top contributing variables with signed z-scores.

## Build steps
1. Implement `detect_joint` beside `detect`.
2. Expose it through a new tool in `agent/tools.py::TOOLS` and mirror it in `mcp_server/server.py` (invariant 7).

## Constraints
- Tools stay read-only.

## Done when
- `detect_joint` works and is exposed as a tool, mirrored in the MCP server.

## Deferred (not required to finish this task)
- Injected-anomaly F1 and false-positive evaluation.
- Golden cases for the new tool.

## Notes
Implemented robust Mahalanobis joint scoring with signed contributors and mirrored read-only agent/MCP tools.
