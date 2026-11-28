import time

from kairos.llm.cache import CacheBackend, SemanticCache
from kairos.llm.embeddings import HashingEmbedder


def assert_cache_contract(cache: CacheBackend) -> None:
    payload = {"answer": "order 12 units"}
    assert cache.get("forecast S01 SKU001", "model-a", "tenant-a") is None
    cache.put("forecast S01 SKU001", "model-a", payload, "tenant-a")
    hit = cache.get("forecast S01 SKU001", "model-a", "tenant-a")
    assert hit is not None
    assert hit["answer"] == payload["answer"]
    assert cache.get("forecast S01 SKU001", "model-b", "tenant-a") is None
    assert cache.get("forecast S01 SKU001", "model-a", "tenant-b") is None
    assert cache.get("forecast S01 SKU002", "model-a", "tenant-a") is None


def test_memory_cache_contract_and_ttl():
    cache = SemanticCache(HashingEmbedder(), ttl_s=0.02)
    assert isinstance(cache, CacheBackend)
    assert_cache_contract(cache)
    time.sleep(0.03)
    assert cache.get("forecast S01 SKU001", "model-a", "tenant-a") is None
