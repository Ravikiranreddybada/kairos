---
id: E-07
title: Feature flags for models, tools and agent behaviour
priority: P2
phase: 2
source: MD §8 (extra)
status: TODO
depends_on: []
effort: 1.5d
adr: none
allowed:
  - NEW src/kairos/flags.py
  - src/kairos/config.py
  - src/kairos/agent/graph.py
  - src/kairos/agent/tools.py
  - NEW tests/unit/test_flags.py
tests:
  - .venv/bin/pytest tests/unit/test_flags.py -q
verify:
  - .venv/bin/pytest tests/unit/test_flags.py -q
---

# E-07 - Feature flags for models, tools and agent behaviour

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P2 · Phase 2 · Effort 1.5d · Audit source: MD §8 (extra)

## Why
New capabilities go to 100% of users at once.

## Current state (checked 2026-11-22)
- No flag code (grep `flag`). Settings are static env values.

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
grep -rni 'feature_flag\|flags' src | head -3
```

## Goal
`FlagSet` (config-based, per tenant overrides, percentage rollout by stable hash of tenant or user). Flags: `new_tool_<name>`, `challenger_serving_pct`, `agent_strong_tier`. Unknown flags default to off. Flag state is logged with each agent trace.

## Steps (do them in order)
1. Create NEW `src/kairos/flags.py` and `Settings.flags: dict[str, ...]`.
2. Gate tool exposure per request through `Copilot._session_ctx` (do not mutate shared `ToolContext`).
3. Tests: deterministic bucketing, tenant override, unknown flag is off, a gated tool is absent from the tool list but the sorted order stays stable (invariant 8).

## Do not
- Do not change `SYSTEM_PROMPT` or tool-definition order.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_flags.py -q`: bucketing, override, default-off, stable tool order.

## Verify
`taskctl verify E-07` runs `make check` first, then every command in the front matter `verify:` list.


## Done when
- Tests pass; eval gate unchanged (`make check`).
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
