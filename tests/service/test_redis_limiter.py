"""RedisTokenBucket: shared contract, one global budget across replicas, fail modes."""

from __future__ import annotations

import importlib.util
import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from kairos.api.redis_limiter import RedisTokenBucket
from kairos.api.security import Limiter, build_limiter
from kairos.config import Settings
from kairos.infra.redis import make_redis

pytestmark = pytest.mark.service

_spec = importlib.util.spec_from_file_location(
    "limiter_contract", Path(__file__).parents[1] / "unit" / "test_limiter_contract.py")
assert _spec and _spec.loader
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


@pytest.fixture(scope="session")
def redis_url() -> str:
    url = os.environ.get("KAIROS_TEST_REDIS_URL")
    if not url:
        pytest.fail("KAIROS_TEST_REDIS_URL is not set. Run `make services-up` and export it, "
                    "e.g. redis://localhost:56379/0")
    return url


@pytest.fixture()
def clean(redis_url: str) -> Iterator[str]:
    r = make_redis(redis_url)
    r.flushdb()
    yield redis_url
    r.flushdb()


class TestRedisLimiter(_mod.LimiterContract):
    @pytest.fixture()
    def make(self, clean: str) -> Callable[[int], tuple[Limiter, Callable[[float], None]]]:
        def _make(rate: int) -> tuple[Limiter, Callable[[float], None]]:
            return RedisTokenBucket(make_redis(clean), rate), time.sleep  # real time, short waits
        return _make


def test_two_replicas_share_one_budget(clean: str) -> None:
    a = RedisTokenBucket(make_redis(clean), 10)
    b = RedisTokenBucket(make_redis(clean), 10)
    results = [(a if i % 2 else b).allow("k")[0] for i in range(14)]
    assert results.count(True) == 10 and results[10:] == [False] * 4  # one global limit, not 2 x 10


def test_build_limiter_picks_redis(clean: str) -> None:
    lim = build_limiter(Settings(limiter_backend="redis", redis_url=clean, rate_limit_per_min=2))
    assert isinstance(lim, RedisTokenBucket)
    assert [lim.allow("k")[0] for _ in range(3)] == [True, True, False]


def test_redis_down_fails_open_by_default() -> None:
    lim = RedisTokenBucket(make_redis("redis://localhost:1/0", timeout_s=0.1), 1)
    assert lim.allow("k") == (True, 0.0)
    assert lim.allow("k") == (True, 0.0)  # no budget is enforced while Redis is down


def test_redis_down_fails_closed_when_asked() -> None:
    lim = RedisTokenBucket(make_redis("redis://localhost:1/0", timeout_s=0.1), 100, fail_closed=True)
    ok, retry = lim.allow("k")
    assert ok is False and retry == 1.0
