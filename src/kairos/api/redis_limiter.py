"""Atomic Redis token bucket shared by all API replicas."""

from __future__ import annotations

import math
from typing import Any

from prometheus_client import Counter

from kairos.observability import get_logger

log = get_logger(__name__)
LIMITER_BACKEND_ERRORS = Counter(
    "kairos_limiter_backend_errors_total", "Redis rate-limiter backend errors", ["mode"]
)

_ALLOW = """
local now_parts = redis.call('TIME')
local now = tonumber(now_parts[1]) + tonumber(now_parts[2]) / 1000000
local capacity = tonumber(ARGV[1])
local refill = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local ttl = tonumber(ARGV[4])
local state = redis.call('HMGET', KEYS[1], 'tokens', 'last')
local tokens = tonumber(state[1]) or capacity
local last = tonumber(state[2]) or now
tokens = math.min(capacity, tokens + (now - last) * refill)
local allowed = 0
local retry = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
else
  retry = (cost - tokens) / refill
end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'last', now)
redis.call('EXPIRE', KEYS[1], ttl)
return {allowed, tostring(retry)}
"""


class RedisTokenBucket:
    def __init__(self, client: Any, rate_per_min: int, fail_closed: bool = False) -> None:
        self.client = client
        self.capacity = float(rate_per_min)
        self.refill_per_s = rate_per_min / 60.0
        self.fail_closed = fail_closed
        self._script = client.register_script(_ALLOW)

    def allow(
        self, key: str, cost: float = 1.0, rate_per_min: int | None = None
    ) -> tuple[bool, float]:
        capacity = self.capacity if rate_per_min is None else float(rate_per_min)
        refill = self.refill_per_s if rate_per_min is None else rate_per_min / 60.0
        try:
            ttl = max(1, math.ceil(2 * capacity / refill))
            result = self._script(
                keys=[f"kairos:global:limiter:v1:{key}"],
                args=[capacity, refill, cost, ttl],
            )
            return bool(int(result[0])), float(result[1])
        except Exception as exc:
            mode = "closed" if self.fail_closed else "open"
            LIMITER_BACKEND_ERRORS.labels(mode).inc()
            log.warning(
                "redis limiter failed",
                fields={"mode": mode, "error": type(exc).__name__},
            )
            return (False, 1.0) if self.fail_closed else (True, 0.0)
