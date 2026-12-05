"""Deterministic, configuration-only feature rollout."""

from hashlib import sha256
from typing import Any


class FlagSet:
    def __init__(self, values: dict[str, Any], tenant_id: str, subject: str = "") -> None:
        self.values, self.key = values, f"{tenant_id}:{subject}"

    def enabled(self, name: str) -> bool:
        value = self.values.get(name, False)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return int(sha256(self.key.encode()).hexdigest()[:8], 16) % 100 < value
        return False
