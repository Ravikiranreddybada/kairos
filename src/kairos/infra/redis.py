"""Shared construction of optional Redis clients."""

from __future__ import annotations

from typing import Any


def redis_client(url: str, socket_timeout_s: float = 0.2) -> Any:
    import redis

    return redis.Redis.from_url(
        url,
        decode_responses=False,
        socket_connect_timeout=socket_timeout_s,
        socket_timeout=socket_timeout_s,
    )
