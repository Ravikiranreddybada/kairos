from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from kairos import observability
from kairos.config import Settings
from kairos.observability import span

pytest.importorskip("opentelemetry.sdk")
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"
PARENT_SPAN = "b7ad6b7169203331"
TRACEPARENT = f"00-{TRACE_ID}-{PARENT_SPAN}-01"
KEY = {"X-API-Key": "test-key"}


@pytest.fixture()
def exporter() -> Iterator[InMemorySpanExporter]:
    mem = InMemorySpanExporter()
    assert observability.configure_otel(exporter=mem)
    yield mem
    observability.shutdown_otel()


def test_settings_has_otlp_endpoint_default_off():
    assert Settings().otlp_endpoint is None


def test_span_without_otel_still_works_and_creates_nothing():
    observability.shutdown_otel()
    with span("unit.plain", tool="x") as rec:
        rec["rows"] = 3
    assert observability.current_traceparent() is None


def test_nested_spans_share_trace_and_carry_attributes(exporter: InMemorySpanExporter):
    with span("unit.root", tier="fast"), span("unit.child", tool="forecast") as rec:
        rec["rows"] = 3
    spans = {s.name: s for s in exporter.get_finished_spans()}
    root, child = spans["unit.root"], spans["unit.child"]
    assert child.parent is not None and child.parent.span_id == root.context.span_id
    assert child.context.trace_id == root.context.trace_id
    assert root.parent is None
    assert child.attributes is not None and child.attributes["tool"] == "forecast"
    assert child.attributes["rows"] == 3
    assert root.attributes is not None and root.attributes["tier"] == "fast"


def test_span_error_sets_error_status(exporter: InMemorySpanExporter):
    with pytest.raises(ValueError), span("unit.boom"):
        raise ValueError("bad")
    (finished,) = exporter.get_finished_spans()
    assert not finished.status.is_ok


def test_incoming_traceparent_becomes_parent_and_is_returned(
    http_client: TestClient, exporter: InMemorySpanExporter
):
    r = http_client.get("/healthz", headers={"traceparent": TRACEPARENT})
    assert r.status_code == 200
    out = r.headers["traceparent"]
    version, trace_id, span_id, flags = out.split("-")
    assert (version, trace_id, flags) == ("00", TRACE_ID, "01")
    assert span_id != PARENT_SPAN
    root = next(s for s in exporter.get_finished_spans() if s.name == "http.request")
    assert format(root.context.trace_id, "032x") == TRACE_ID
    assert root.parent is not None and format(root.parent.span_id, "016x") == PARENT_SPAN


def test_traceparent_returned_without_otel(http_client: TestClient):
    observability.shutdown_otel()
    r = http_client.get("/healthz", headers={"traceparent": TRACEPARENT})
    assert r.headers["traceparent"].split("-")[1] == TRACE_ID
    fresh = http_client.get("/healthz")
    assert len(fresh.headers["traceparent"].split("-")[1]) == 32


def test_chat_request_is_one_root_with_agent_llm_and_tool_children(
    http_client: TestClient, exporter: InMemorySpanExporter
):
    r = http_client.post("/v1/agent/chat", headers=KEY, json={"message": "forecast for S01 SKU002"})
    assert r.status_code == 200
    spans = exporter.get_finished_spans()
    roots = [s for s in spans if s.parent is None]
    assert [s.name for s in roots] == ["http.request"]
    root = roots[0]
    assert {s.context.trace_id for s in spans} == {root.context.trace_id}
    by_name: dict[str, list] = {}
    for s in spans:
        by_name.setdefault(s.name, []).append(s)
    assert {"agent.ask", "llm.call", "tool.call"} <= set(by_name)
    ask = by_name["agent.ask"][0]
    assert ask.parent is not None and ask.parent.span_id == root.context.span_id
    for s in by_name["llm.call"] + by_name["tool.call"]:
        assert s.parent is not None
    assert all("tier" in (s.attributes or {}) for s in by_name["llm.call"])
    assert all("tool" in (s.attributes or {}) for s in by_name["tool.call"])
    assert root.attributes is not None and root.attributes["http.route"] == "/v1/agent/chat"
