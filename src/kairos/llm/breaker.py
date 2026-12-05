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
  The cap is checked before a call, so calls already in flight can overshoot it.
"""

from __future__ import annotations

import copy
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

    def _check_budget(self) -> None:
        for key, limit in self._limits():
            if limit is None:
                continue
            try:
                spent = self.budget.spent(key)
            except Exception as exc:
                # Fail closed: degraded answers are still answers; uncapped spend is not.
                log.warning("llm budget store failed", fields={"error": type(exc).__name__})
                raise LLMUnavailable("LLM budget cannot be checked") from exc
            if spent >= limit:
                scope = "all tenants" if key.endswith(_ALL_TENANTS) else "this tenant"
                raise LLMUnavailable(f"daily LLM budget spent for {scope}")

    def _charge(self, cost: float) -> None:
        if cost <= 0:
            return
        total_key, tenant_key = (key for key, _ in self._limits())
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
        self._check_budget()
        used = self._route(tier)
        breaker = self.breakers[used]
        try:
            response = self.inner.complete(
                tier=used, system=system, messages=messages, tools=tools, max_tokens=max_tokens
            )
        except LLMUnavailable:
            breaker.failure()
            raise
        except BaseException:
            breaker.release()
            raise
        breaker.success()
        self._charge(response.cost_usd)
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
        self._check_budget()
        used = self._route(tier)
        breaker = self.breakers[used]
        try:
            response = await self.inner.acomplete(
                tier=used, system=system, messages=messages, tools=tools, max_tokens=max_tokens
            )
        except LLMUnavailable:
            breaker.failure()
            raise
        except BaseException:
            breaker.release()
            raise
        breaker.success()
        self._charge(response.cost_usd)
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
