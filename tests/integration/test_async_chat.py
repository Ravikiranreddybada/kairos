import asyncio
import time
from dataclasses import dataclass

import httpx
import pytest

from kairos.api.main import app
from kairos.api.security import TokenBucket


@dataclass
class _Result:
    def to_dict(self):
        return {
            "answer": "ok",
            "status": "ok",
            "citations": [],
            "tool_calls": [],
            "grounding": {},
            "data_version": "test",
            "tier": "fast",
            "usage": {},
            "cost_usd": 0,
            "latency_ms": 1,
            "trace_id": "test",
        }


class _SlowCopilot:
    def __init__(self, delay: float) -> None:
        self.delay = delay
        self.inflight = 0
        self.max_inflight = 0

    def ask(self, message: str, session_id: str):
        self.inflight += 1
        self.max_inflight = max(self.max_inflight, self.inflight)
        try:
            time.sleep(self.delay)
            return _Result()
        finally:
            self.inflight -= 1


@pytest.mark.asyncio
async def test_chat_concurrency_is_bounded_and_health_stays_fast(system, monkeypatch):
    original = system.copilot
    slow = _SlowCopilot(0.15)
    system.copilot = slow
    monkeypatch.setattr(system.settings, "llm_max_concurrency", 2)
    monkeypatch.setattr(system.settings, "request_timeout_s", 1)
    app.state.system = system
    app.state.limiter = TokenBucket(1000)
    app.state.llm_semaphore = asyncio.Semaphore(2)
    transport = httpx.ASGITransport(app=app)
    headers = {"x-api-key": "test-key"}
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            chats = [
                asyncio.create_task(
                    client.post(
                        "/v1/agent/chat",
                        json={"message": f"forecast S01 SKU001 request {index}"},
                        headers=headers,
                    )
                )
                for index in range(50)
            ]
            await asyncio.sleep(0.02)
            started = time.perf_counter()
            health = await client.get("/healthz")
            elapsed = time.perf_counter() - started
            responses = await asyncio.gather(*chats)
        assert health.status_code == 200
        assert elapsed < 0.1
        assert slow.max_inflight == 2
        assert sum(response.status_code == 200 for response in responses) == 2
        assert all(response.status_code in (200, 429) for response in responses)
        assert all(
            response.headers.get("retry-after") == "1"
            for response in responses
            if response.status_code == 429
        )
    finally:
        system.copilot = original


@pytest.mark.asyncio
async def test_chat_deadline_returns_problem_detail(system, monkeypatch):
    original = system.copilot
    system.copilot = _SlowCopilot(0.2)
    monkeypatch.setattr(system.settings, "llm_max_concurrency", 1)
    monkeypatch.setattr(system.settings, "request_timeout_s", 0.02)
    app.state.system = system
    app.state.limiter = TokenBucket(1000)
    app.state.llm_semaphore = asyncio.Semaphore(1)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/v1/agent/chat",
                json={"message": "forecast S01 SKU001"},
                headers={"x-api-key": "test-key"},
            )
        assert response.status_code == 504
        assert response.json()["type"] == "about:blank"
        assert response.json()["title"] == "Chat request timed out"
    finally:
        system.copilot = original
