"""RedisSemanticCache: shared contract + restart survival + outage = miss (needs `make services-up`)."""

from __future__ import annotations

import importlib.util
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from kairos.infra.redis import make_redis
from kairos.llm.embeddings import HashingEmbedder
from kairos.llm.redis_cache import RedisSemanticCache

pytestmark = pytest.mark.service

_spec = importlib.util.spec_from_file_location(
    "cache_contract", Path(__file__).parents[1] / "unit" / "test_cache_contract.py")
assert _spec and _spec.loader
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
CacheContract, Q, PAYLOAD = _mod.CacheContract, _mod.Q, _mod.PAYLOAD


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


def _cache(url: str, ttl_s: float = 3600.0) -> RedisSemanticCache:
    return RedisSemanticCache(HashingEmbedder(), make_redis(url), 0.92, ttl_s=ttl_s)


class TestRedisContract(CacheContract):
    @pytest.fixture()
    def make(self, clean: str) -> Callable[..., RedisSemanticCache]:
        return lambda ttl_s=3600.0: _cache(clean, ttl_s)


def test_survives_process_restart(clean: str) -> None:
    _cache(clean).put(Q, "run1", PAYLOAD)
    fresh = _cache(clean)  # a new client and cache object = a new process
    assert fresh.get(Q, "run1") is not None


def test_lookup_is_bounded(clean: str) -> None:
    c = RedisSemanticCache(HashingEmbedder(), make_redis(clean), 0.92, max_per_scope=5)
    for i in range(20):
        c.put(f"question number {i}", "run1", PAYLOAD)
    r = make_redis(clean)
    sizes = [r.llen(k) for k in r.scan_iter("kairos:cache:v1:*:idx")]
    assert sizes and max(sizes) <= 5


def test_redis_down_is_a_miss_not_an_error() -> None:
    dead = RedisSemanticCache(HashingEmbedder(), make_redis("redis://127.0.0.1:1/0"), 0.92)
    dead.put(Q, "run1", PAYLOAD)  # no-op, must not raise
    assert dead.get(Q, "run1") is None
