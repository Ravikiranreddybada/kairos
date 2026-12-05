"""Redis key naming: all application keys are namespaced and versioned."""
from __future__ import annotations

from typing import Any


def redis_key(tenant_id: str, area: str, *parts: Any, version: str = "v1") -> str:
    return ":".join(("kairos", tenant_id.replace(":", "_"), area, version, *(str(x).replace(":", "_") for x in parts)))
