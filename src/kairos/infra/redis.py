"""Shared Redis client factory (cache, rate limiter, idempotency keys)."""

from __future__ import annotations

import redis


def make_redis(url: str, timeout_s: float = 0.5) -> redis.Redis:
    """Client with short timeouts: a slow Redis must never stall a request."""
    return redis.Redis.from_url(url, socket_timeout=timeout_s, socket_connect_timeout=timeout_s,
                                health_check_interval=30)
