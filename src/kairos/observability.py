"""Structured logging, lightweight tracing and Prometheus metrics.

Design: one module, zero hard dependency on a tracing backend. Spans are
emitted as JSON log lines carrying ``trace_id``/``span_id`` so any log
pipeline (Loki, CloudWatch, Datadog) can rebuild the tree. Swapping in
OpenTelemetry later only touches this file (see ADR-0009).
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from prometheus_client import Counter, Gauge, Histogram

_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
_span_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("span_id", default=None)
_otel_tracer: Any | None = None


def configure_otel(endpoint: str | None) -> None:
    """Configure optional OTLP export without making OTel a base dependency."""
    global _otel_tracer
    if not endpoint or _otel_tracer is not None:
        return
    try:
        from opentelemetry import trace as otel_trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError as exc:
        raise RuntimeError("KAIROS_OTLP_ENDPOINT requires the kairos[otel] extra") from exc
    provider = TracerProvider(resource=Resource.create({"service.name": "kairos"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    otel_trace.set_tracer_provider(provider)
    _otel_tracer = otel_trace.get_tracer("kairos")


def extract_otel_context(headers: Any) -> Any | None:
    """Extract a W3C parent context, when the optional tracing backend is enabled."""
    if _otel_tracer is None:
        return None
    from opentelemetry.propagate import extract

    return extract(headers)


def current_traceparent() -> str | None:
    """Return the active W3C traceparent header for response propagation."""
    if _otel_tracer is None:
        return None
    from opentelemetry import trace as otel_trace

    span_context = otel_trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return None
    flags = f"{int(span_context.trace_flags):02x}"
    return f"00-{span_context.trace_id:032x}-{span_context.span_id:016x}-{flags}"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": round(record.created, 3),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "trace_id": _trace_id.get(),
            "span_id": _span_id.get(),
        }
        extra = getattr(record, "fields", None)
        if extra:
            payload.update(extra)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    if any(isinstance(h.formatter, JsonFormatter) for h in root.handlers):
        return
    handler = logging.StreamHandler(sys.stderr)  # stdout stays clean for CLI JSON output
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]
    root.setLevel(level)


def get_logger(name: str) -> logging.LoggerAdapter[logging.Logger]:
    class _Adapter(logging.LoggerAdapter[logging.Logger]):
        def process(self, msg: Any, kwargs: Any) -> tuple[Any, Any]:
            fields = kwargs.pop("fields", None)
            if fields:
                kwargs.setdefault("extra", {})["fields"] = fields
            return msg, kwargs

    return _Adapter(logging.getLogger(name), {})


def new_trace_id() -> str:
    return uuid.uuid4().hex


def current_trace_id() -> str | None:
    return _trace_id.get()


@contextmanager
def trace(trace_id: str | None = None) -> Iterator[str]:
    tid = trace_id or new_trace_id()
    token = _trace_id.set(tid)
    try:
        yield tid
    finally:
        try:
            _trace_id.reset(token)
        except ValueError:  # generator resumed in another thread/context (e.g. SSE)
            _trace_id.set(None)


_log = get_logger("kairos.span")


@contextmanager
def span(name: str, **attrs: Any) -> Iterator[dict[str, Any]]:
    """Time a unit of work. Mutate the yielded dict to attach result attributes."""
    sid = uuid.uuid4().hex[:16]
    parent = _span_id.get()
    token = _span_id.set(sid)
    otel_context = attrs.pop("_otel_context", None)
    record: dict[str, Any] = dict(attrs)
    start = time.perf_counter()
    status = "ok"
    otel_span = None
    otel_scope = None
    if _otel_tracer is not None:
        otel_scope = _otel_tracer.start_as_current_span(name, context=otel_context)
        otel_span = otel_scope.__enter__()
        for key, value in record.items():
            otel_span.set_attribute(key, value)
    try:
        yield record
    except Exception:
        status = "error"
        if otel_span is not None:
            from opentelemetry.trace import Status, StatusCode

            otel_span.set_status(Status(StatusCode.ERROR))
        raise
    finally:
        if otel_span is not None and otel_scope is not None:
            for key, value in record.items():
                otel_span.set_attribute(key, value)
            otel_scope.__exit__(None, None, None)
        elapsed_ms = (time.perf_counter() - start) * 1000
        _span_id.reset(token)
        _log.info(
            name,
            fields={"span": name, "span_id": sid, "parent_span_id": parent, "duration_ms": round(elapsed_ms, 2),
                    "status": status, **record},
        )


# --- Metrics ----------------------------------------------------------------
HTTP_LATENCY = Histogram(
    "kairos_http_request_seconds", "HTTP latency", ["route", "method", "status"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
LLM_TOKENS = Counter("kairos_llm_tokens_total", "LLM tokens", ["model", "direction"])
LLM_COST = Counter("kairos_llm_cost_usd_total", "LLM spend in USD", ["model"])
LLM_LATENCY = Histogram("kairos_llm_call_seconds", "LLM call latency", ["model"])
TOOL_CALLS = Counter("kairos_agent_tool_calls_total", "Agent tool calls", ["tool", "status"])
CACHE_HITS = Counter("kairos_semantic_cache_total", "Semantic cache lookups", ["result"])
LLM_BREAKER_STATE = Gauge(
    "kairos_llm_breaker_state", "LLM circuit breaker: 0 closed, 1 half-open, 2 open", ["tier"]
)
# No tenant label on these two: /metrics is unauthenticated and must not list tenants.
LLM_BUDGET_SPENT = Gauge("kairos_llm_budget_spent_usd", "LLM spend today (UTC) across tenants")
LEDGER_CHAIN_VALID = Gauge(
    "kairos_ledger_chain_valid", "1 = every checked audit chain is intact, 0 = a chain is broken"
)
DECISION_FVA = Gauge("kairos_decision_fva_percent", "Forecast value-add from approved planner overrides")
LEDGER_CHAIN_VALID.set(float("nan"))  # unknown until a check runs; an "== 0" alert stays quiet
_broken_chains: set[str] = set()


def record_chain_check(tenant_id: str, ok: bool) -> None:
    if ok:
        _broken_chains.discard(tenant_id)
    else:
        _broken_chains.add(tenant_id)
    LEDGER_CHAIN_VALID.set(0 if _broken_chains else 1)

FEATURE_OUT_OF_RANGE = Counter(
    "kairos_feature_out_of_range_total", "served feature values outside the training range", ["feature"]
)
