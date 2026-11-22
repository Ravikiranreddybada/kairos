"""P0-04: the chat path is async, bounded and has a deadline (offline: FakeLLM that sleeps)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from kairos.llm.client import FakeLLM, LLMGate, LLMOverloaded

H = {"X-API-Key": "test-key"}
QUESTION = "Should we reorder SKU002 at S01? run {i}"


class SlowFake(FakeLLM):
    """FakeLLM that takes ``delay_s`` per call and counts calls that run at the same time."""

    def __init__(self, delay_s: float) -> None:
        self.delay_s = delay_s
        self.in_flight = 0
        self.max_in_flight = 0

    async def acomplete(self, **kw: Any) -> Any:
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            return await super().acomplete(**kw)
        finally:
            self.in_flight -= 1


@pytest.fixture()
def run_app(system: Any, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Any]:
    """run_app(llm, fn, max_concurrency=16, max_queue=100, timeout_s=30) -> fn(client) result."""
    from kairos.api.main import app

    def _run(llm: FakeLLM, fn: Callable[[httpx.AsyncClient], Awaitable[Any]], *, max_concurrency: int = 16,
             max_queue: int = 100, timeout_s: float = 30.0) -> Any:
        monkeypatch.setattr(system.copilot, "llm", llm)
        monkeypatch.setattr(system.copilot, "cache", None)  # every chat must reach the LLM
        monkeypatch.setattr(system.copilot, "gate", LLMGate(max_concurrency, max_queue))
        monkeypatch.setattr(system.settings, "request_timeout_s", timeout_s)
        app.state.system = system

        async def go() -> Any:
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
                    return await fn(client)

        return asyncio.run(go())

    return _run


def _chat(client: httpx.AsyncClient, i: int) -> Awaitable[httpx.Response]:
    return client.post("/v1/agent/chat", headers=H,
                       json={"message": QUESTION.format(i=i), "session_id": f"async-{i}"})


def test_health_stays_fast_while_50_slow_chats_run(run_app: Callable[..., Any]) -> None:
    llm = SlowFake(delay_s=0.6)

    async def scenario(client: httpx.AsyncClient) -> tuple[list[int], list[float]]:
        chats = [asyncio.create_task(_chat(client, i)) for i in range(50)]
        for _ in range(300):  # wait until all 50 chats are parked inside the LLM call
            if llm.in_flight == 50:
                break
            await asyncio.sleep(0.01)
        assert llm.in_flight == 50
        latencies = []
        for _ in range(10):
            t = time.perf_counter()
            r = await client.get("/healthz")
            latencies.append(time.perf_counter() - t)
            assert r.status_code == 200
            await asyncio.sleep(0.02)
        return [(await c).status_code for c in chats], latencies

    codes, latencies = run_app(llm, scenario, max_concurrency=50)
    assert codes == [200] * 50
    assert max(latencies) < 0.1, latencies


def test_semaphore_caps_concurrent_llm_calls(run_app: Callable[..., Any]) -> None:
    llm = SlowFake(delay_s=0.1)

    async def scenario(client: httpx.AsyncClient) -> list[int]:
        return [r.status_code for r in await asyncio.gather(*[_chat(client, i) for i in range(12)])]

    assert run_app(llm, scenario, max_concurrency=3) == [200] * 12
    assert llm.max_in_flight == 3


def test_full_queue_returns_429_with_retry_after(run_app: Callable[..., Any]) -> None:
    llm = SlowFake(delay_s=0.3)

    async def scenario(client: httpx.AsyncClient) -> list[httpx.Response]:
        return list(await asyncio.gather(*[_chat(client, i) for i in range(8)]))

    res = run_app(llm, scenario, max_concurrency=1, max_queue=1)
    codes = [r.status_code for r in res]
    assert set(codes) <= {200, 429} and 200 in codes and 429 in codes, codes
    for r in res:
        if r.status_code == 429:
            assert int(r.headers["retry-after"]) >= 1
            assert "busy" in r.json()["detail"]
    assert llm.max_in_flight == 1


def test_deadline_returns_504_and_cancels_the_llm_call(run_app: Callable[..., Any]) -> None:
    llm = SlowFake(delay_s=2.0)

    async def scenario(client: httpx.AsyncClient) -> tuple[httpx.Response, float, int]:
        t = time.perf_counter()
        r = await _chat(client, 0)
        elapsed = time.perf_counter() - t
        await asyncio.sleep(0.1)
        return r, elapsed, llm.in_flight

    r, elapsed, in_flight = run_app(llm, scenario, timeout_s=0.3)
    assert r.status_code == 504
    assert "deadline" in r.json()["detail"]
    assert elapsed < 1.0
    assert in_flight == 0  # the pending LLM call was cancelled, not left running


def test_fake_llm_sync_and_async_agree() -> None:
    llm = FakeLLM()
    kw: dict[str, Any] = {"tier": "fast", "system": "s", "tools": [],
                          "messages": [{"role": "user", "content": QUESTION.format(i=1)}]}
    sync = llm.complete(**kw)
    asynced = asyncio.run(llm.acomplete(**kw))
    assert (sync.text, [c.name for c in sync.tool_calls]) == (asynced.text, [c.name for c in asynced.tool_calls])


def test_gate_rejects_only_when_slots_and_queue_are_full() -> None:
    async def scenario() -> None:
        gate = LLMGate(max_concurrency=1, max_queue=1, retry_after_s=2.0)
        started = asyncio.Event()
        release = asyncio.Event()

        async def hold() -> None:
            async with gate.slot():
                started.set()
                await release.wait()

        first = asyncio.create_task(hold())
        await started.wait()
        second = asyncio.create_task(hold())  # waits in the queue
        await asyncio.sleep(0.01)
        with pytest.raises(LLMOverloaded) as e:
            async with gate.slot():
                await asyncio.sleep(0)
        assert e.value.retry_after_s == 2.0
        release.set()
        await asyncio.gather(first, second)

    asyncio.run(scenario())
