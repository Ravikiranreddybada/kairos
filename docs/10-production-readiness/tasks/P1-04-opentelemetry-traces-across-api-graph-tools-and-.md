---
id: P1-04
title: OpenTelemetry traces across API, graph, tools and LLM calls
priority: P1
phase: 2
source: PDF P1#4; MD §10
status: IN_PROGRESS
depends_on: []
effort: 2d
adr: none
allowed:
  - src/kairos/observability.py
  - src/kairos/api/main.py
  - src/kairos/agent/graph.py
  - src/kairos/config.py
  - pyproject.toml
  - uv.lock
  - NEW tests/unit/test_otel.py
tests:
  - .venv/bin/pytest tests/unit/test_otel.py -q
verify:
  - .venv/bin/pytest tests/unit/test_otel.py -q
  - grep -q 'otlp_endpoint' src/kairos/config.py
---

# P1-04 - OpenTelemetry traces across API, graph, tools and LLM calls

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 2d · Audit source: PDF P1#4; MD §10

## Why
Traces are only JSON logs. No waterfall view in Jaeger or Datadog.

## Current state (checked 2026-11-22)
- `src/kairos/observability.py` has `trace()`, `span()` (`:~100` area), `new_trace_id()` and Prometheus metrics. `CLAUDE.md` gotcha: `trace()` context is not safe across SSE generator threads.
- Spans are used in `agent/graph.py` (`span('llm.call')`) and `agent/tools.py:310` (`span('tool.call')`).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 60,123p src/kairos/observability.py
grep -rn 'span(' src | head
```

## Goal
`span()` also creates an OpenTelemetry span when `Settings.otlp_endpoint` is set. W3C `traceparent` is accepted and returned. The API request span is the root of graph, tool and LLM spans. OTel is an optional extra; with no endpoint nothing changes.

## Steps (do them in order)
1. Add optional extra `otel` (`opentelemetry-sdk`, OTLP exporter) in `pyproject.toml`.
2. Inside `span()`: if OTel is configured, start an OTel span with the same name and attributes. Keep the existing JSON log output.
3. Accept and emit `traceparent` in the `observe` middleware.
4. Tests with an in-memory span exporter: a chat request produces one root span with child spans for graph nodes, tools and the LLM call; attributes carry tool name and tier.

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not import OTel at module top level when the extra is missing.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_otel.py -q`: in-memory exporter sees root + child spans with attributes; no OTel installed path still works.

## Verify
`taskctl verify P1-04` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `grep -q 'otlp_endpoint' src/kairos/config.py`

## Done when
- Trace tree test passes.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
