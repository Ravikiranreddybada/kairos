import os
import time

import pytest

from kairos.infra.redis import redis_client
from kairos.llm.embeddings import HashingEmbedder
from kairos.llm.redis_cache import RedisSemanticCache


def _url() -> str:
    url = os.environ.get("KAIROS_TEST_REDIS_URL")
    if not url:
        pytest.fail("KAIROS_TEST_REDIS_URL must identify an isolated Redis service")
    return url


@pytest.mark.service
def test_redis_cache_contract_restart_survival_and_ttl():
    client = redis_client(_url())
    client.flushdb()
    first = RedisSemanticCache(client, HashingEmbedder(), ttl_s=1, max_items=4)
    assert first.get("forecast S01 SKU001", "model-a", "tenant-a") is None
    first.put("forecast S01 SKU001", "model-a", {"answer": "12"}, "tenant-a")
    second = RedisSemanticCache(redis_client(_url()), HashingEmbedder(), ttl_s=1, max_items=4)
    assert second.get("forecast S01 SKU001", "model-a", "tenant-a")["answer"] == "12"
    assert second.get("forecast S01 SKU001", "model-b", "tenant-a") is None
    assert second.get("forecast S01 SKU001", "model-a", "tenant-b") is None
    assert second.get("forecast S01 SKU002", "model-a", "tenant-a") is None
    time.sleep(1.1)
    assert second.get("forecast S01 SKU001", "model-a", "tenant-a") is None


@pytest.mark.service
def test_redis_outage_is_always_a_cache_miss():
    cache = RedisSemanticCache(
        redis_client("redis://127.0.0.1:1/15", socket_timeout_s=0.05),
        HashingEmbedder(),
        ttl_s=60,
    )
    assert cache.get("forecast S01 SKU001", "model-a") is None
    cache.put("forecast S01 SKU001", "model-a", {"answer": "12"})
