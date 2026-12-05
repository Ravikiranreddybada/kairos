---
id: P1-04
title: OpenTelemetry traces across API, graph, tools and LLM calls
priority: P1
phase: 2
source: PDF P1#4; MD §10
status: DONE
depends_on: []
adr: none
files:
  - src/kairos/observability.py
  - src/kairos/api/main.py
  - src/kairos/config.py
  - pyproject.toml
  - uv.lock
---

# P1-04 - OpenTelemetry traces across API, graph, tools and LLM calls

> Priority P1 · Phase 2 · Source: PDF P1#4; MD §10  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
Traces are only JSON logs. No waterfall view in Jaeger or Datadog.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/observability.py` has `trace()`, `span()` (`:~100` area), `new_trace_id()` and Prometheus metrics. `CLAUDE.md` gotcha: `trace()` context is not safe across SSE generator threads.
- Spans are used in `agent/graph.py` (`span('llm.call')`) and `agent/tools.py:310` (`span('tool.call')`).

## Goal
`span()` also creates an OpenTelemetry span when `Settings.otlp_endpoint` is set. W3C `traceparent` is accepted and returned. The API request span is the root of graph, tool and LLM spans. OTel is an optional extra; with no endpoint nothing changes.

## Build steps
1. Add optional extra `otel` (`opentelemetry-sdk`, OTLP exporter) in `pyproject.toml`.
2. Inside `span()`: if OTel is configured, start an OTel span with the same name and attributes. Keep the existing JSON log output.
3. Accept and emit `traceparent` in the `observe` middleware.

## Libraries
New extra `otel`: `opentelemetry-sdk`, `opentelemetry-exporter-otlp`.

## Constraints
- Do not import OTel at module top level when the extra is missing.

## Done when
- Spans export over OTLP when `otlp_endpoint` is set; nothing changes without it.

## Deferred (not required to finish this task)
- Span-tree test.
- Pointing at a real collector.

## Notes
_Decisions taken, files touched, anything NOT RUN._
