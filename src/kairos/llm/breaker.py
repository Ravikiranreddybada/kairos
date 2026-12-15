"""Circuit breaker, tier fallback and daily spend cap around any ``LLMClient``.

* **Breaker** (one per tier): ``llm_breaker_failures`` consecutive
  ``LLMUnavailable`` errors open it. While open, calls fail at once instead of
  waiting for the provider timeout. After the cooldown one probe is let through.
  ``LLMBadRequest`` is a bug, not an outage, and never counts.
* **Fallback**: strong tier open and fast tier healthy -> use the fast tier.
  Message history is passed through unchanged (the API ignores thinking blocks
  the new model cannot read).
* **Budget**: once the UTC day's spend reaches the cap, calls raise
  ``LLMUnavailable``. The graph then answers from tool results (degraded mode).
  Calls reserve estimated maximum spend before dispatch; reported usage settles the reservation.
"""

from __future__ import annotations

import copy
import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from kairos.config import Settings
from kairos.llm.client import LLMClient, LLMResponse, LLMUnavailable, Tier
from kairos.observability import LLM_BREAKER_STATE, LLM_BUDGET_SPENT, get_logger

log = get_logger(__name__)

CLOSED, HALF_OPEN, OPEN = "closed", "half_open", "open"
_GAUGE = {CLOSED: 0, HALF_OPEN: 1, OPEN: 2}
_ALL_TENANTS = "*"
_BUDGET_TTL_S = 48 * 3600


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int,
        cooldown_s: float,
        clock: Callable[[], float] = time.monotonic,
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._on_change = on_change
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at = 0.0
        self._probing = False
        self.state = CLOSED
        self._set(CLOSED)

    def _set(self, state: str) -> None:
        self.state = state
        if self._on_change:
            self._on_change(state)

    def allow(self) -> bool:
        """May a call go out now? In half-open exactly one caller gets ``True``."""
        with self._lock:
            if self.state == OPEN and self._clock() - self._opened_at >= self.cooldown_s:
                self._set(HALF_OPEN)
                self._probing = False
            if self.state == CLOSED:
                return True
            if self.state == HALF_OPEN and not self._probing:
                self._probing = True
                return True
            return False

    def success(self) -> None:
        with self._lock:
            self._failures = 0
            self._probing = False
            self._set(CLOSED)

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            self._probing = False
            if self.state == HALF_OPEN or self._failures >= self.failure_threshold:
                self._opened_at = self._clock()
                self._set(OPEN)

    def release(self) -> None:
        """The call ended without saying anything about the provider: free the probe slot."""
        with self._lock:
            self._probing = False


@runtime_checkable
class BudgetStore(Protocol):
    def spent(self, key: str) -> float: ...

    def add(self, key: str, amount: float) -> float: ...

    def reserve(self, limits: list[tuple[str, float | None]], amount: float) -> bool: ...


class MemoryBudgetStore:
    def __init__(self) -> None:
        self._spent: dict[str, float] = {}
        self._lock = threading.Lock()

    def spent(self, key: str) -> float:
        with self._lock:
            return self._spent.get(key, 0.0)

    def add(self, key: str, amount: float) -> float:
        with self._lock:
            day = key.partition(":")[0]
            self._spent = {k: v for k, v in self._spent.items() if k.partition(":")[0] >= day}
            self._spent[key] = self._spent.get(key, 0.0) + amount
            return self._spent[key]


    def reserve(self, limits: list[tuple[str, float | None]], amount: float) -> bool:
        with self._lock:
            day = limits[0][0].partition(":")[0]
            self._spent = {k: v for k, v in self._spent.items() if k.partition(":")[0] >= day}
            if any(limit is not None and (limit == 0 or self._spent.get(key, 0.0) + amount > limit)
                   for key, limit in limits):
                return False
            for key, _ in limits:
                self._spent[key] = self._spent.get(key, 0.0) + amount
            return True


class RedisBudgetStore:
    def __init__(self, client: Any) -> None:
        self.client = client

    @staticmethod
    def _key(key: str) -> str:
        return f"kairos:llm:budget:v1:{key}"

    def spent(self, key: str) -> float:
        return float(self.client.get(self._key(key)) or 0.0)

    def add(self, key: str, amount: float) -> float:
        pipeline = self.client.pipeline()
        pipeline.incrbyfloat(self._key(key), amount)
        pipeline.expire(self._key(key), _BUDGET_TTL_S)
        return float(pipeline.execute()[0])


    def reserve(self, limits: list[tuple[str, float | None]], amount: float) -> bool:
        script = """
        local amount = tonumber(ARGV[1])
        for i = 1, #KEYS do
            local cap = tonumber(ARGV[i + 2])
            local existing = tonumber(redis.call('GET', KEYS[i]) or '0')
            if cap == 0 or (cap > 0 and existing + amount > cap) then
                return 0
            end
        end
        for i = 1, #KEYS do
            redis.call('INCRBYFLOAT', KEYS[i], ARGV[1])
            redis.call('EXPIRE', KEYS[i], ARGV[2])
        end
        return 1
        """
        return bool(self.client.eval(
            script, len(limits), *(self._key(key) for key, _ in limits),
            amount, _BUDGET_TTL_S, *(limit if limit is not None else -1 for _, limit in limits),
        ))


def build_budget_store(settings: Settings) -> BudgetStore:
    backend = settings.llm_budget_backend
    if backend == "auto":
        shared = (settings.limiter_backend, settings.cache_backend)
        backend = "redis" if "redis" in shared else "memory"
    if backend == "redis":
        from kairos.infra.redis import redis_client

        return RedisBudgetStore(redis_client(settings.redis_url))
    return MemoryBudgetStore()


def _utc_day() -> str:
    return datetime.now(UTC).date().isoformat()


def _gauge_setter(tier: Tier) -> Callable[[str], None]:
    gauge = LLM_BREAKER_STATE.labels(tier)

    def record(state: str) -> None:
        gauge.set(_GAUGE[state])

    return record


class ResilientLLM:
    def __init__(
        self,
        inner: LLMClient,
        settings: Settings,
        budget: BudgetStore | None = None,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], str] = _utc_day,
    ) -> None:
        self.inner = inner
        self.settings = settings
        self.tenant_id = settings.tenant_id
        self.budget = budget or MemoryBudgetStore()
        self._today = today
        self.breakers: dict[Tier, CircuitBreaker] = {}
        tiers: tuple[Tier, ...] = ("strong", "fast")
        for tier in tiers:
            self.breakers[tier] = CircuitBreaker(
                settings.llm_breaker_failures,
                settings.llm_breaker_cooldown_s,
                clock,
                on_change=_gauge_setter(tier),
            )

    def for_tenant(self, tenant_id: str) -> ResilientLLM:
        """Same provider, breakers and store; spend is charged to ``tenant_id``."""
        bound = copy.copy(self)
        bound.tenant_id = tenant_id
        return bound

    # -- budget ---------------------------------------------------------------
    def _limits(self) -> list[tuple[str, float | None]]:
        day = self._today()
        quota = self.settings.tenant_quotas.get(self.tenant_id)
        return [
            (f"{day}:{_ALL_TENANTS}", self.settings.llm_daily_budget_usd),
            (f"{day}:{self.tenant_id}", quota.llm_daily_budget_usd if quota else None),
        ]

    def _reserve(
        self, tier: Tier, system: str, messages: list[dict[str, Any]],
        tools: list[dict[str, Any]], max_tokens: int,
    ) -> tuple[list[tuple[str, float | None]], float]:
        limits = self._limits()
        if all(limit is None for _, limit in limits):
            return limits, 0.0
        prices = (
            (self.settings.gemini_price_fast, self.settings.gemini_price_strong)
            if self.settings.llm_provider == "gemini"
            else (self.settings.llm_price_fast, self.settings.llm_price_strong)
        )
        pin, pout = prices[tier == "strong"]
        # UTF-8 bytes bound payload tokens conservatively. Include provider framing and cache writes.
        tokens = len(json.dumps([system, messages, tools], ensure_ascii=False, default=str).encode()) + 4096
        amount = (1.25 * pin * tokens + pout * max_tokens) * (1 + self.settings.llm_max_retries) / 1_000_000
        try:
            allowed = self.budget.reserve(limits, amount)
        except Exception as exc:
            log.warning("llm budget store failed", fields={"error": type(exc).__name__})
            raise LLMUnavailable("LLM budget cannot be checked") from exc
        if not allowed:
            raise LLMUnavailable("daily LLM budget cannot cover another request")
        return limits, amount

    def _charge(self, limits: list[tuple[str, float | None]], cost: float) -> None:
        if not cost:
            return
        total_key, tenant_key = (key for key, _ in limits)
        try:
            LLM_BUDGET_SPENT.set(self.budget.add(total_key, cost))
            self.budget.add(tenant_key, cost)
        except Exception as exc:
            log.warning("llm spend not recorded", fields={"error": type(exc).__name__})

    # -- routing --------------------------------------------------------------
    def _route(self, tier: Tier) -> Tier:
        if self.breakers[tier].allow():
            return tier
        if tier == "strong" and self.breakers["fast"].allow():
            log.warning("strong tier unavailable; using the fast tier")
            return "fast"
        raise LLMUnavailable(f"circuit open for the {tier} tier")

    def complete(
        self,
        *,
        tier: Tier,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 16000,
    ) -> LLMResponse:
        used = self._route(tier)
        breaker = self.breakers[used]
        try:
            limits, reserved = self._reserve(used, system, messages, tools, max_tokens)
        except LLMUnavailable:
            breaker.release()
            raise
        try:
            response = self.inner.complete(
                tier=used, system=system, messages=messages, tools=tools, max_tokens=max_tokens
            )
        except LLMUnavailable:
            breaker.failure()
            self._charge(limits, -reserved)  # the call failed: give the reservation back
            raise
        except BaseException:
            breaker.release()
            self._charge(limits, -reserved)
            raise
        breaker.success()
        self._charge(limits, response.cost_usd - reserved)
        return response

    async def acomplete(
        self,
        *,
        tier: Tier,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int = 16000,
    ) -> LLMResponse:
        used = self._route(tier)
        breaker = self.breakers[used]
        try:
            limits, reserved = self._reserve(used, system, messages, tools, max_tokens)
        except LLMUnavailable:
            breaker.release()
            raise
        try:
            response = await self.inner.acomplete(
                tier=used, system=system, messages=messages, tools=tools, max_tokens=max_tokens
            )
        except LLMUnavailable:
            breaker.failure()
            self._charge(limits, -reserved)  # the call failed: give the reservation back
            raise
        except BaseException:
            breaker.release()
            self._charge(limits, -reserved)
            raise
        breaker.success()
        self._charge(limits, response.cost_usd - reserved)
        return response

    def status(self) -> dict[str, Any]:
        """For ``/readyz``: informational, never a readiness failure."""
        out: dict[str, Any] = {
            "breakers": {tier: breaker.state for tier, breaker in self.breakers.items()},
            "daily_budget_usd": self.settings.llm_daily_budget_usd,
        }
        try:
            out["spent_today_usd"] = round(self.budget.spent(f"{self._today()}:{_ALL_TENANTS}"), 6)
        except Exception:
            out["spent_today_usd"] = None
        return out
