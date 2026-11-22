"""Bounded retries for explicitly named transient failures."""

from __future__ import annotations

import random as random_module
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def retry(
    operation: Callable[[], T],
    *,
    transient_exceptions: tuple[type[BaseException], ...],
    attempts: int = 3,
    base_delay_s: float = 0.05,
    max_delay_s: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    random: Callable[[], float] = random_module.random,
) -> T:
    """Run an operation with full-jitter backoff for named exception types only."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    if base_delay_s < 0 or max_delay_s < 0:
        raise ValueError("retry delays must be non-negative")

    for attempt in range(attempts):
        try:
            return operation()
        except transient_exceptions:
            if attempt + 1 == attempts:
                raise
            ceiling = min(max_delay_s, base_delay_s * (2**attempt))
            sleep(random() * ceiling)

    raise RuntimeError("retry loop exited without a result")
