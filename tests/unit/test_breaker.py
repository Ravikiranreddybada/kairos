"""P0-14: circuit breaker state machine, fallback-tier routing and daily budget (injected clock, no sleeping)."""

from __future__ import annotations

from typing import Any

import pytest

from kairos.config import Settings
from kairos.llm.breaker import CircuitBreaker
from kairos.llm.client import (
    FakeLLM,
    LLMBadRequest,
    LLMResponse,
    LLMUnavailable,
    ResilientLLM,
    Tier,
    Usage,
)


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def make(threshold: int = 3, cooldown: float = 30.0) -> tuple[CircuitBreaker, Clock]:
    clock = Clock()
    return CircuitBreaker(failure_threshold=threshold, cooldown_s=cooldown, clock=clock), clock


def test_starts_closed_and_allows() -> None:
    b, _ = make()
    assert b.state == "closed"
    assert b.allow()


def test_opens_after_n_consecutive_failures() -> None:
    b, _ = make(threshold=3)
    for _ in range(2):
        assert b.allow()
        b.record_failure()
    assert b.state == "closed"
    assert b.allow()
    b.record_failure()
    assert b.state == "open"
    assert not b.allow()


def test_success_resets_the_failure_count() -> None:
    b, _ = make(threshold=3)
    b.record_failure()
    b.record_failure()
    b.record_success()
    b.record_failure()
    b.record_failure()
    assert b.state == "closed"


def test_open_until_cooldown_then_one_probe() -> None:
    b, clock = make(threshold=1, cooldown=30)
    b.record_failure()
    assert not b.allow()
    clock.t += 29.9
    assert not b.allow()
    clock.t += 0.2
    assert b.allow()  # the probe
    assert b.state == "half_open"
    assert not b.allow()  # only one probe at a time


def test_probe_success_closes() -> None:
    b, clock = make(threshold=1, cooldown=30)
    b.record_failure()
    clock.t += 31
    assert b.allow()
    b.record_success()
    assert b.state == "closed"
    assert b.allow()


def test_probe_failure_reopens_with_fresh_cooldown() -> None:
    b, clock = make(threshold=1, cooldown=30)
    b.record_failure()
    clock.t += 31
    assert b.allow()
    b.record_failure()
    assert b.state == "open"
    clock.t += 29
    assert not b.allow()
    clock.t += 2
    assert b.allow()


def test_neutral_outcome_releases_the_probe_slot() -> None:
    b, clock = make(threshold=1, cooldown=30)
    b.record_failure()
    clock.t += 31
    assert b.allow()
    b.release()
    assert b.state == "half_open"
    assert b.allow()  # a new probe may go


def test_invalid_config_rejected() -> None:
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0, cooldown_s=1)
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=1, cooldown_s=0)


# ---------------------------------------------------------------- ResilientLLM
class Scripted(FakeLLM):
    """Provider stand-in. ``outcomes[tier]`` is 'ok', 'down' or 'bad'; records every call."""

    def __init__(self, strong: str = "ok", fast: str = "ok", cost: float = 0.0) -> None:
        self.outcomes = {"strong": strong, "fast": fast}
        self.cost = cost
        self.calls: list[str] = []

    def _go(self, tier: str) -> LLMResponse:
        self.calls.append(tier)
        outcome = self.outcomes[tier]
        if outcome == "down":
            raise LLMUnavailable("provider 503")
        if outcome == "bad":
            raise LLMBadRequest("bug")
        return LLMResponse("hi", [], [{"type": "text", "text": "hi"}], "end_turn", f"m-{tier}",
                           Usage(input_tokens=10, output_tokens=5), self.cost, 1.0)

    def complete(self, **kw: Any) -> LLMResponse:
        return self._go(kw["tier"])

    async def acomplete(self, **kw: Any) -> LLMResponse:
        return self._go(kw["tier"])


def call(llm: ResilientLLM, tier: Tier = "strong") -> LLMResponse:
    return llm.complete(tier=tier, system="s", messages=[{"role": "user", "content": "q"}], tools=[])


def wrap(inner: Scripted, *, threshold: int = 2, cooldown: float = 30.0, budget: float = 0.0
         ) -> tuple[ResilientLLM, Clock]:
    clock = Clock()
    s = Settings(llm_breaker_failures=threshold, llm_breaker_cooldown_s=cooldown, llm_daily_budget_usd=budget)
    return ResilientLLM(inner, s, clock=clock), clock


def test_no_provider_calls_while_open() -> None:
    inner = Scripted(strong="down", fast="down")
    llm, _ = wrap(inner, threshold=2)
    for _ in range(2):
        with pytest.raises(LLMUnavailable):
            call(llm, "strong")
        with pytest.raises(LLMUnavailable):
            call(llm, "fast")
    n = len(inner.calls)
    for _ in range(20):
        with pytest.raises(LLMUnavailable):
            call(llm, "strong")
    assert len(inner.calls) == n


def test_strong_open_routes_to_fast_tier() -> None:
    inner = Scripted(strong="down", fast="ok")
    llm, _ = wrap(inner, threshold=2)
    for _ in range(2):  # strong fails, the same request is served by fast
        assert call(llm, "strong").model == "m-fast"
    assert llm.breakers["strong"].state == "open"
    inner.calls.clear()
    assert call(llm, "strong").model == "m-fast"
    assert inner.calls == ["fast"]  # strong not tried while open


def test_bad_request_never_trips_the_breaker() -> None:
    inner = Scripted(strong="bad")
    llm, _ = wrap(inner, threshold=2)
    for _ in range(10):
        with pytest.raises(LLMBadRequest):
            call(llm, "strong")
    assert llm.breakers["strong"].state == "closed"
    assert len(inner.calls) == 10


def test_half_open_probe_closes_on_success() -> None:
    inner = Scripted(strong="down", fast="down")
    llm, clock = wrap(inner, threshold=1, cooldown=30)
    with pytest.raises(LLMUnavailable):
        call(llm, "strong")
    with pytest.raises(LLMUnavailable):
        call(llm, "fast")
    inner.outcomes.update(strong="ok", fast="ok")
    clock.t += 31
    assert call(llm, "strong").model == "m-strong"
    assert llm.breakers["strong"].state == "closed"


def test_half_open_probe_failure_reopens() -> None:
    inner = Scripted(strong="down", fast="down")
    llm, clock = wrap(inner, threshold=1, cooldown=30)
    with pytest.raises(LLMUnavailable):
        call(llm, "strong")
    with pytest.raises(LLMUnavailable):
        call(llm, "fast")
    clock.t += 31
    with pytest.raises(LLMUnavailable):
        call(llm, "strong")  # probe fails
    inner.calls.clear()
    with pytest.raises(LLMUnavailable):
        call(llm, "strong")
    assert inner.calls == []


def test_daily_budget_stops_calls() -> None:
    inner = Scripted(cost=0.6)
    llm, _ = wrap(inner, budget=1.0)
    call(llm)
    call(llm)  # 1.2 spent, now over
    n = len(inner.calls)
    with pytest.raises(LLMUnavailable, match="budget"):
        call(llm)
    assert len(inner.calls) == n
    assert llm.spent_usd == pytest.approx(1.2)


def test_budget_resets_next_utc_day() -> None:
    inner = Scripted(cost=2.0)
    llm, clock = wrap(inner, budget=1.0)
    call(llm)
    with pytest.raises(LLMUnavailable):
        call(llm)
    clock.t += 86_400
    call(llm)  # new day, budget fresh


def test_budget_zero_means_unlimited() -> None:
    inner = Scripted(cost=100.0)
    llm, _ = wrap(inner, budget=0.0)
    for _ in range(5):
        call(llm)


def test_budget_denial_does_not_trip_breaker() -> None:
    inner = Scripted(cost=2.0)
    llm, _ = wrap(inner, threshold=1, budget=1.0)
    call(llm)
    for _ in range(3):
        with pytest.raises(LLMUnavailable):
            call(llm)
    assert llm.breakers["strong"].state == "closed"


def test_metrics_exported() -> None:
    from prometheus_client import generate_latest

    inner = Scripted(strong="down", fast="down")
    llm, _ = wrap(inner, threshold=1)
    with pytest.raises(LLMUnavailable):
        call(llm, "strong")
    text = generate_latest().decode()
    assert 'llm_breaker_state{tier="strong"} 2.0' in text
    assert "llm_budget_spent_usd" in text
