"""Redis token bucket: one budget per key, shared by every replica.

One Lua script does refill + take in a single round trip, so it is atomic. Time comes from the
Redis server (``TIME``), not from the replicas, so clock skew between pods cannot change the
refill. If Redis is down the limiter fails OPEN (request passes, warning + metric) unless
``fail_closed`` is set, then it rejects with a 1 s retry.
"""

from __future__ import annotations

import math

import redis
from prometheus_client import Counter

from kairos.observability import get_logger

log = get_logger("kairos.limiter")
PREFIX = "kairos:rl:v1"
LIMITER_ERRORS = Counter("kairos_limiter_errors_total", "Redis limiter failures", ["mode"])

_LUA = """
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
local cap, rate, cost = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local h = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens, ts = tonumber(h[1]), tonumber(h[2])
if tokens == nil then tokens = cap; ts = now end
tokens = math.min(cap, tokens + math.max(0, now - ts) * rate)
local allowed, retry = 0, 0
if tokens >= cost then
  tokens = tokens - cost; allowed = 1
else
  retry = math.ceil((cost - tokens) / rate)
end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(cap / rate) + 1000)
return {allowed, retry}
"""


class RedisTokenBucket:
    def __init__(self, client: redis.Redis, rate_per_min: int, *, fail_closed: bool = False,
                 prefix: str = PREFIX) -> None:
        self.client = client
        self.capacity = float(rate_per_min)
        self._rate_per_ms = rate_per_min / 60_000.0
        self.fail_closed = fail_closed
        self.prefix = prefix
        self._script = client.register_script(_LUA)

    def allow(self, key: str, cost: float = 1.0) -> tuple[bool, float]:
        try:
            allowed, retry_ms = self._script(keys=[f"{self.prefix}:{key}"],
                                             args=[self.capacity, self._rate_per_ms, cost])
        except (redis.RedisError, OSError) as e:
            mode = "closed" if self.fail_closed else "open"
            LIMITER_ERRORS.labels(mode).inc()
            log.warning("rate limiter unavailable", fields={"mode": f"fail-{mode}", "error": str(e)})
            return (False, 1.0) if self.fail_closed else (True, 0.0)
        return bool(int(allowed)), math.ceil(int(retry_ms)) / 1000.0
