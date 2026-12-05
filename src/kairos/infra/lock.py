"""Ownership-safe Redis lease useful for jobs outside HTTP requests."""

from __future__ import annotations

import secrets
from typing import Any


class RedisLock:
    _RELEASE = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"

    def __init__(self, client: Any, key: str, ttl_ms: int = 900_000) -> None:
        self.client, self.key, self.ttl_ms = client, key, ttl_ms
        self.token: str | None = None

    def acquire(self) -> bool:
        self.token = secrets.token_urlsafe(24)
        if self.client.set(self.key, self.token, nx=True, px=self.ttl_ms):
            return True
        self.token = None
        return False

    def release(self) -> bool:
        if self.token is None:
            return False
        token, self.token = self.token, None
        return bool(self.client.eval(self._RELEASE, 1, self.key, token))
