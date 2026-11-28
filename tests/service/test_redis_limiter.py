import os

import pytest

from kairos.api.redis_limiter import RedisTokenBucket
from kairos.infra.redis import redis_client


def _url() -> str:
    url = os.environ.get("KAIROS_TEST_REDIS_URL")
    if not url:
        pytest.fail("KAIROS_TEST_REDIS_URL must identify an isolated Redis service")
    return url


@pytest.mark.service
def test_two_redis_limiters_share_budget_and_weight_cost():
    client = redis_client(_url())
    client.flushdb()
    first = RedisTokenBucket(client, rate_per_min=60)
    second = RedisTokenBucket(redis_client(_url()), rate_per_min=60)
    assert first.allow("key-a", cost=40) == (True, 0.0)
    allowed, retry = second.allow("key-a", cost=30)
    assert allowed is False
    assert 9 <= retry <= 11
    assert second.allow("key-b", cost=60) == (True, 0.0)


@pytest.mark.service
def test_redis_limiter_outage_fail_modes():
    down = redis_client("redis://127.0.0.1:1/15", socket_timeout_s=0.05)
    assert RedisTokenBucket(down, 60, fail_closed=False).allow("key-a") == (True, 0.0)
    allowed, retry = RedisTokenBucket(down, 60, fail_closed=True).allow("key-a")
    assert allowed is False
    assert retry == 1.0
