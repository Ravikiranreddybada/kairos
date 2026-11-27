"""Bounded retries for explicitly identified transient failures."""

import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def retry(operation: Callable[[], T], *, transient: tuple[type[Exception], ...],
          attempts: int = 3, base_delay: float = 0.05) -> T:
    if attempts < 1 or base_delay < 0:
        raise ValueError("attempts must be positive and delay non-negative")
    for attempt in range(attempts):
        try:
            return operation()
        except transient:
            if attempt == attempts - 1:
                raise
            time.sleep(random.uniform(0, base_delay * (2 ** attempt)))
    raise RuntimeError("retry attempts exhausted")
