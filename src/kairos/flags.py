"""Deterministic configuration-backed feature flags."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from typing import Any


class FlagSet:
    """Resolve defaults, tenant overrides, and stable percentage rollouts."""

    def __init__(self, config: Mapping[str, Any]) -> None:
        self._config = dict(config)

    def has(self, name: str) -> bool:
        return name in self._config

    @staticmethod
    def _bucket(subject: str) -> float:
        digest = hashlib.sha256(subject.encode()).digest()
        return int.from_bytes(digest[:8], "big") * 100 / 2**64

    def enabled(self, name: str, *, tenant: str | None = None, user: str | None = None) -> bool:
        if name not in self._config:
            return False
        rule = self._config[name]
        if isinstance(rule, bool):
            return rule
        if isinstance(rule, int | float):
            rollout_pct = float(rule)
            default = False
            tenants: Mapping[str, Any] = {}
        elif isinstance(rule, Mapping):
            default = bool(rule.get("default", False))
            rollout_pct = float(rule.get("rollout_pct", 0))
            raw_tenants = rule.get("tenants", {})
            tenants = raw_tenants if isinstance(raw_tenants, Mapping) else {}
        else:
            return False

        if tenant is not None and tenant in tenants:
            return bool(tenants[tenant])
        if default:
            return True
        if not 0 <= rollout_pct <= 100:
            raise ValueError(f"flag {name!r} rollout_pct must be between 0 and 100")
        subject = f"{tenant or ''}:{user or ''}"
        return self._bucket(subject) < rollout_pct

    def state(self, *, tenant: str | None = None, user: str | None = None) -> dict[str, bool]:
        return {name: self.enabled(name, tenant=tenant, user=user) for name in sorted(self._config)}

    def enabled_tools(
        self,
        tool_names: Iterable[str],
        *,
        tenant: str | None = None,
        user: str | None = None,
    ) -> frozenset[str]:
        enabled = []
        for tool_name in tool_names:
            flag = f"new_tool_{tool_name}"
            if not self.has(flag) or self.enabled(flag, tenant=tenant, user=user):
                enabled.append(tool_name)
        return frozenset(enabled)
