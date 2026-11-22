"""One contract for every semantic-cache backend. Memory runs here; Redis in tests/service."""

from __future__ import annotations

import time
from collections.abc import Callable

import pytest

from kairos.llm.cache import CacheBackend, SemanticCache
from kairos.llm.embeddings import HashingEmbedder

Q = "Should we reorder SKU002 at S01?"
PAYLOAD = {"answer": "Reorder 40 units.", "citations": ["c1"]}

Factory = Callable[..., CacheBackend]


class CacheContract:
    """Subclasses provide the `make` fixture: make(ttl_s=3600.0) -> a fresh, empty cache."""

    def test_miss_then_hit(self, make: Factory) -> None:
        c = make()
        assert c.get(Q, "run1") is None
        c.put(Q, "run1", PAYLOAD)
        hit = c.get(Q, "run1")
        assert hit is not None and hit["answer"] == PAYLOAD["answer"]
        assert hit["cache"]["matched_question"] == Q

    def test_new_data_version_is_a_miss(self, make: Factory) -> None:
        c = make()
        c.put(Q, "run1", PAYLOAD)
        assert c.get(Q, "run2") is None
        assert c.get(Q, "run1") is not None

    def test_scope_change_is_a_miss(self, make: Factory) -> None:
        c = make()
        c.put(Q, "run1", PAYLOAD, scope="sl=0.99")
        assert c.get(Q, "run1", scope="sl=0.95") is None
        assert c.get(Q, "run1", scope="sl=0.99") is not None

    def test_entity_mismatch_is_a_miss(self, make: Factory) -> None:
        c = make()
        c.put(Q, "run1", PAYLOAD)
        assert c.get("Should we reorder SKU003 at S01?", "run1") is None

    def test_ttl_expiry(self, make: Factory) -> None:
        c = make(ttl_s=1.0)
        c.put(Q, "run1", PAYLOAD)
        assert c.get(Q, "run1") is not None
        time.sleep(1.3)
        assert c.get(Q, "run1") is None


class TestMemoryContract(CacheContract):
    @pytest.fixture()
    def make(self) -> Factory:
        return lambda ttl_s=3600.0: SemanticCache(HashingEmbedder(), 0.92, ttl_s=ttl_s)
