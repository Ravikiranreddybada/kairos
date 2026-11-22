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
import re
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from typing import Any

from prometheus_client import Counter, Gauge, Histogram

_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
_span_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("span_id", default=None)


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


# --- OpenTelemetry (optional) -------------------------------------------------
# Imported lazily: with no `otel` extra or no endpoint, nothing below is touched.
_otel: dict[str, Any] | None = None
_TRACEPARENT = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")


def configure_otel(endpoint: str | None = None, *, exporter: Any = None, service_name: str = "kairos") -> bool:
    """Turn on OTel export. Returns False (and stays off) if nothing to export to or the extra is missing."""
    global _otel
    if exporter is None and not endpoint:
        return False
    try:
        from opentelemetry import trace as otel_trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
    except ImportError:
        logging.getLogger(__name__).warning("otlp_endpoint set but the 'otel' extra is not installed; tracing off")
        return False
    shutdown_otel()
    if exporter is None:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        processor: Any = BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
    else:
        processor = SimpleSpanProcessor(exporter)
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(processor)
    _otel = {"provider": provider, "tracer": provider.get_tracer("kairos"), "api": otel_trace}
    return True


def shutdown_otel() -> None:
    global _otel
    state, _otel = _otel, None
    if state is not None:
        state["provider"].shutdown()


def _otel_attr(value: Any) -> Any:
    if isinstance(value, (bool, int, float, str)):
        return value
    return json.dumps(value, default=str)


def parse_traceparent(header: str | None) -> tuple[str, str, str] | None:
    """Return (trace_id, parent_span_id, flags) for a valid W3C traceparent, else None."""
    m = _TRACEPARENT.match((header or "").strip().lower())
    if not m or m.group(1) == "0" * 32 or m.group(2) == "0" * 16:
        return None
    return m.group(1), m.group(2), m.group(3)


def current_traceparent() -> str | None:
    """W3C traceparent of the active OTel span, or None when tracing is off."""
    if _otel is None:
        return None
    ctx = _otel["api"].get_current_span().get_span_context()
    if not ctx.is_valid:
        return None
    return f"00-{ctx.trace_id:032x}-{ctx.span_id:016x}-{int(ctx.trace_flags):02x}"


@contextmanager
def remote_parent(traceparent: str | None) -> Iterator[None]:
    """Make an incoming traceparent the parent of spans started inside the block."""
    parsed = parse_traceparent(traceparent)
    if _otel is None or parsed is None:
        yield
        return
    from opentelemetry import context as otel_context

    api = _otel["api"]
    trace_id, parent_id, flags = parsed
    remote = api.NonRecordingSpan(api.SpanContext(
        trace_id=int(trace_id, 16), span_id=int(parent_id, 16), is_remote=True,
        trace_flags=api.TraceFlags(int(flags, 16))))
    token = otel_context.attach(api.set_span_in_context(remote))
    try:
        yield
    finally:
        otel_context.detach(token)


@contextmanager
def span(name: str, **attrs: Any) -> Iterator[dict[str, Any]]:
    """Time a unit of work. Mutate the yielded dict to attach result attributes.

    When OTel is configured the same span (name + attributes) is also exported.
    """
    sid = uuid.uuid4().hex[:16]
    parent = _span_id.get()
    token = _span_id.set(sid)
    record: dict[str, Any] = dict(attrs)
    start = time.perf_counter()
    status = "ok"
    with ExitStack() as stack:
        otel_span = None
        if _otel is not None:
            otel_span = stack.enter_context(_otel["tracer"].start_as_current_span(
                name, attributes={k: _otel_attr(v) for k, v in attrs.items()}))
        try:
            yield record
        except Exception:
            status = "error"
            raise
        finally:
            if otel_span is not None:
                otel_span.set_attributes({k: _otel_attr(v) for k, v in record.items()})
            _log_span(name, sid, parent, token, start, status, record)


def _log_span(name: str, sid: str, parent: str | None, token: Any, start: float, status: str,
              record: dict[str, Any]) -> None:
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
LLM_BREAKER_STATE = Gauge("llm_breaker_state", "LLM circuit breaker per tier: 0 closed, 1 half-open, 2 open", ["tier"])
LLM_BUDGET_SPENT = Gauge("llm_budget_spent_usd", "LLM spend so far in the current UTC day (USD)")
TOOL_CALLS = Counter("kairos_agent_tool_calls_total", "Agent tool calls", ["tool", "status"])
CACHE_HITS = Counter("kairos_semantic_cache_total", "Semantic cache lookups", ["result"])
LEDGER_CHAIN_VALID = Gauge("ledger_chain_valid", "1 if the decision-ledger hash chain verifies, else 0")
