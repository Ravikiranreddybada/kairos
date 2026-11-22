"""Circuit breaker for LLM providers (closed -> open -> half-open).

Pure state machine, no provider imports. The clock is injected so tests never sleep.
Thread-safe: the sync CLI/SSE path and the async API path share one instance per tier.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Literal

State = Literal["closed", "open", "half_open"]


class CircuitBreaker:
    """After ``failure_threshold`` consecutive failures the breaker opens for ``cooldown_s``.

    Then one probe is allowed (half-open). A probe success closes it; a probe failure reopens it
    with a fresh cooldown. While open (or while a probe is in flight) ``allow()`` is False.
    """

    def __init__(self, failure_threshold: int, cooldown_s: float,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if cooldown_s <= 0:
            raise ValueError("cooldown_s must be > 0")
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._lock = threading.Lock()
        self._state: State = "closed"
        self._failures = 0
        self._opened_at = 0.0
        self._probing = False

    @property
    def state(self) -> State:
        with self._lock:
            return self._state

    def allow(self) -> bool:
        """True if a call may go to the provider. In half-open this claims the single probe slot."""
        with self._lock:
            if self._state == "closed":
                return True
            if self._state == "open":
                if self._clock() - self._opened_at < self.cooldown_s:
                    return False
                self._state = "half_open"
                self._probing = False
            if self._probing:
                return False
            self._probing = True
            return True

    def record_success(self) -> None:
        with self._lock:
            self._state = "closed"
            self._failures = 0
            self._probing = False

    def record_failure(self) -> None:
        with self._lock:
            self._probing = False
            self._failures += 1
            if self._state == "half_open" or self._failures >= self.failure_threshold:
                self._state = "open"
                self._opened_at = self._clock()

    def release(self) -> None:
        """Neutral outcome (e.g. our own bad request, or a cancelled call): free the probe slot, no verdict."""
        with self._lock:
            self._probing = False
