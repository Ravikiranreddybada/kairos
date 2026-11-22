"""P0-14: sustained provider outage. After the breaker opens the provider gets zero calls and chats still answer."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from kairos.config import Settings
from kairos.llm.client import FakeLLM, LLMUnavailable, ResilientLLM


class DownProvider(FakeLLM):
    def __init__(self) -> None:
        self.calls = 0

    def complete(self, **kw: Any) -> Any:
        self.calls += 1
        raise LLMUnavailable("provider 503")

    async def acomplete(self, **kw: Any) -> Any:
        self.calls += 1
        raise LLMUnavailable("provider 503")


@pytest.fixture()
def outage(system: Any, monkeypatch: pytest.MonkeyPatch) -> tuple[DownProvider, ResilientLLM]:
    provider = DownProvider()
    llm = ResilientLLM(provider, Settings(llm_breaker_failures=2, llm_breaker_cooldown_s=3600))
    monkeypatch.setattr(system.copilot, "llm", llm)
    monkeypatch.setattr(system.copilot, "cache", None)
    return provider, llm


def test_zero_provider_calls_while_open_and_answers_degrade(system: Any, outage: Any) -> None:
    provider, llm = outage
    q = "Should we reorder SKU002 at S01?"
    for _ in range(4):  # two tiers x two failures is enough to open both
        system.copilot.ask(q, session_id="outage")
    assert llm.breakers["strong"].state == "open"
    assert llm.breakers["fast"].state == "open"
    before = provider.calls
    results = [system.copilot.ask(q, session_id=f"outage-{i}") for i in range(25)]
    assert provider.calls == before  # zero provider calls while open
    assert all(r.status == "degraded" for r in results)
    assert all("SKU002" in r.answer for r in results)  # still answered from tool evidence


def test_async_path_also_skips_provider_while_open(system: Any, outage: Any) -> None:
    provider, _ = outage
    q = "Should we reorder SKU002 at S01?"

    async def go() -> Any:
        for i in range(4):
            await system.copilot.aask(q, session_id=f"a{i}")
        before = provider.calls
        r = await system.copilot.aask(q, session_id="a-final")
        assert provider.calls == before
        return r

    assert asyncio.run(go()).status == "degraded"
