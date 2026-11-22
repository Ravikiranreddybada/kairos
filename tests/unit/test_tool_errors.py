from __future__ import annotations

import logging

from kairos.agent.tools import execute
from kairos.observability import TOOL_CALLS, trace


def _counter_value(tool: str, status: str) -> float:
    for metric in TOOL_CALLS.collect():
        for sample in metric.samples:
            if sample.name.endswith("_total") and sample.labels == {"tool": tool, "status": status}:
                return float(sample.value)
    return 0.0


def test_unexpected_tool_error_logs_traceback_and_returns_sanitised_text(system, monkeypatch, caplog):
    secret = "raw-provider-secret"

    def crash(*_args, **_kwargs):
        raise RuntimeError(secret)

    monkeypatch.setattr(system.forecasts, "forecast", crash)
    before = _counter_value("get_forecast", "internal_error")

    with caplog.at_level(logging.ERROR, logger="kairos.agent.tools"), trace("trace-contract-123"):
        outcome = execute(
            system.ctx,
            "get_forecast",
            {"store_id": "S01", "sku_id": "SKU002", "horizon_days": 7},
        )

    assert outcome.is_error
    assert outcome.output == {"error": "internal tool error: RuntimeError"}
    assert secret not in str(outcome.output)
    assert len(caplog.records) == 1
    record = caplog.records[0]
    assert record.exc_info is not None
    assert record.fields == {"tool": "get_forecast", "trace_id": "trace-contract-123"}
    assert secret not in record.getMessage()
    assert _counter_value("get_forecast", "internal_error") == before + 1
