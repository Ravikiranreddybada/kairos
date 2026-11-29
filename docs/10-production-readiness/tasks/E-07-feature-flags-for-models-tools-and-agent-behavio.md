---
id: E-07
title: Feature flags for models, tools and agent behaviour
priority: P2
phase: 2
source: MD §8 (extra)
status: TODO
depends_on: []
adr: none
files:
  - NEW src/kairos/flags.py
  - src/kairos/config.py
  - src/kairos/agent/graph.py
  - src/kairos/agent/tools.py
---

# E-07 - Feature flags for models, tools and agent behaviour

> Priority P2 · Phase 2 · Source: MD §8 (extra)  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
New capabilities go to 100% of users at once.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- No flag code (grep `flag`). Settings are static env values.

## Goal
`FlagSet` (config-based, per tenant overrides, percentage rollout by stable hash of tenant or user). Flags: `new_tool_<name>`, `challenger_serving_pct`, `agent_strong_tier`. Unknown flags default to off. Flag state is logged with each agent trace.

## Build steps
1. Create NEW `src/kairos/flags.py` and `Settings.flags: dict[str, ...]`.
2. Gate tool exposure per request through `Copilot._session_ctx` (do not mutate shared `ToolContext`).

## Constraints
- Do not change `SYSTEM_PROMPT` or tool-definition order.

## Done when
- `FlagSet` gates tools per request without changing `SYSTEM_PROMPT` or tool order.

## Deferred (not required to finish this task)
- Bucketing, override and gating tests.

## Notes
_Decisions taken, files touched, anything NOT RUN._
