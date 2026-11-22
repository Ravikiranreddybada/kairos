"""E-01: dedicated bounded executors; SSE streams without blocking the event loop."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from kairos.llm.client import FakeLLM

H = {"X-API-Key": "test-key"}
BODY = {"message": "Should we reorder SKU002 at S01?", "session_id": "ex"}


class BlockingFake(FakeLLM):
    """Sync ``complete`` blocks on an event: holds an agent worker until the test releases it."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = 0
        self.threads: set[str] = set()

    def complete(self, **kw: Any) -> Any:
        self.threads.add(threading.current_thread().name)
        self.started += 1
        self.release.wait(timeout=10)
        return super().complete(**kw)


@pytest.fixture()
def run_app(system: Any, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Any]:
    from kairos.api.main import app

    def _run(llm: FakeLLM, fn: Callable[[httpx.AsyncClient], Awaitable[Any]], *, workers: int = 2,
             queue: int = 0) -> Any:
        monkeypatch.setattr(system.copilot, "llm", llm)
        monkeypatch.setattr(system.copilot, "cache", None)
        monkeypatch.setattr(system.settings, "agent_executor_workers", workers)
        monkeypatch.setattr(system.settings, "agent_executor_queue", queue)
        app.state.system = system

        async def go() -> Any:
            async with app.router.lifespan_context(app):
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
                    return await fn(client)

        return asyncio.run(go())

    return _run


def _events(text: str) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


def test_sse_streams_node_events_then_result(run_app: Callable[..., Any]) -> None:
    async def scenario(client: httpx.AsyncClient) -> httpx.Response:
        return await client.post("/v1/agent/chat/stream", headers=H, json=BODY)

    r = run_app(FakeLLM(), scenario)
    assert r.status_code == 200
    ev = _events(r.text)
    assert ev[0]["event"] == "node"
    assert ev[-1]["event"] == "result"
    assert "SKU002" in ev[-1]["answer"]


def test_health_stays_fast_while_agent_pool_is_full(run_app: Callable[..., Any]) -> None:
    llm = BlockingFake()

    async def scenario(client: httpx.AsyncClient) -> tuple[list[float], list[int]]:
        streams = [asyncio.create_task(client.post("/v1/agent/chat/stream", headers=H,
                                                    json={**BODY, "session_id": f"s{i}"})) for i in range(2)]
        for _ in range(200):  # both agent workers are now parked inside the LLM call
            if llm.started >= 2:
                break
            await asyncio.sleep(0.01)
        lat = []
        for _ in range(10):
            t = time.perf_counter()
            assert (await client.get("/healthz")).status_code == 200
            lat.append(time.perf_counter() - t)
            await asyncio.sleep(0.01)
        llm.release.set()
        return lat, [(await s).status_code for s in streams]

    lat, codes = run_app(llm, scenario, workers=2)
    assert max(lat) < 0.1, lat
    assert codes == [200, 200]


def test_saturated_agent_pool_returns_503_with_retry_after(run_app: Callable[..., Any]) -> None:
    llm = BlockingFake()

    async def scenario(client: httpx.AsyncClient) -> httpx.Response:
        first = asyncio.create_task(client.post("/v1/agent/chat/stream", headers=H, json=BODY))
        for _ in range(200):
            if llm.started >= 1:
                break
            await asyncio.sleep(0.01)
        extra = await client.post("/v1/agent/chat/stream", headers=H, json={**BODY, "session_id": "extra"})
        llm.release.set()
        assert (await first).status_code == 200
        return extra

    r = run_app(llm, scenario, workers=1, queue=0)
    assert r.status_code == 503
    assert int(r.headers["retry-after"]) >= 1
    assert "busy" in r.json()["detail"]


def test_stream_runs_in_the_agent_executor_not_the_default_pool(run_app: Callable[..., Any]) -> None:
    llm = BlockingFake()
    llm.release.set()

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await client.post("/v1/agent/chat/stream", headers=H, json=BODY)).status_code == 200

    run_app(llm, scenario)
    assert llm.threads
    assert all(n.startswith("kairos-agent") for n in llm.threads), llm.threads


def test_executors_are_separate_and_closed_on_shutdown(system: Any) -> None:
    from kairos.api.main import app

    app.state.system = system

    async def go() -> Any:
        async with app.router.lifespan_context(app):
            ex = app.state.executors
            assert len({id(ex.agent), id(ex.query), id(ex.train)}) == 3
            return ex

    ex = asyncio.run(go())
    with pytest.raises(RuntimeError):
        ex.agent.submit_raw(lambda: None)
