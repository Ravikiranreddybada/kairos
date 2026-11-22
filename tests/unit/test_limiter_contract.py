"""One contract for every Limiter. Memory runs here (fake clock); Redis in tests/service."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from kairos.api.security import Limiter, TokenBucket, build_limiter
from kairos.config import Settings

# make(rate_per_min) -> (limiter, advance(seconds))
Factory = Callable[[int], tuple[Limiter, Callable[[float], None]]]


class LimiterContract:
    """Subclasses provide the `make` fixture."""

    def test_allows_up_to_capacity_then_blocks(self, make: Factory) -> None:
        lim, _ = make(3)
        assert [lim.allow("k")[0] for _ in range(3)] == [True, True, True]
        ok, retry = lim.allow("k")
        assert ok is False and retry > 0

    def test_cost_weighting(self, make: Factory) -> None:
        lim, _ = make(10)
        assert lim.allow("k", 5.0) == (True, 0.0)
        assert lim.allow("k", 5.0) == (True, 0.0)
        assert lim.allow("k", 1.0)[0] is False

    def test_keys_are_independent(self, make: Factory) -> None:
        lim, _ = make(1)
        assert lim.allow("a")[0] is True
        assert lim.allow("a")[0] is False
        assert lim.allow("b")[0] is True

    def test_refills_over_time(self, make: Factory) -> None:
        lim, advance = make(600)  # 10 tokens per second
        assert lim.allow("k", 600.0)[0] is True  # drain the whole bucket in one call
        assert lim.allow("k", 3.0)[0] is False
        advance(0.5)
        assert lim.allow("k", 3.0)[0] is True  # about 5 tokens came back

    def test_retry_after_matches_the_deficit(self, make: Factory) -> None:
        lim, _ = make(60)  # 1 token per second
        assert lim.allow("k", 60.0)[0] is True
        ok, retry = lim.allow("k", 5.0)
        assert ok is False and 4.5 <= retry <= 5.5


class _Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class TestMemoryLimiter(LimiterContract):
    @pytest.fixture()
    def make(self) -> Factory:
        def _make(rate: int) -> tuple[Limiter, Callable[[float], None]]:
            clock = _Clock()
            return TokenBucket(rate, clock=clock), lambda s: setattr(clock, "t", clock.t + s)
        return _make


def test_default_backend_is_the_in_memory_bucket() -> None:
    assert isinstance(build_limiter(Settings()), TokenBucket)


def test_redis_backend_needs_a_url() -> None:
    with pytest.raises(ValueError, match="KAIROS_REDIS_URL"):
        Settings(limiter_backend="redis")
