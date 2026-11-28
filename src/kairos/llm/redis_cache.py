"""Bounded, TTL-backed semantic answer cache for Redis."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

import numpy as np

from kairos.llm.cache import entities
from kairos.llm.embeddings import Embedder
from kairos.llm.guardrails import redact_pii
from kairos.observability import CACHE_HITS, get_logger

log = get_logger(__name__)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class RedisSemanticCache:
    def __init__(
        self,
        client: Any,
        embedder: Embedder,
        threshold: float = 0.92,
        ttl_s: int = 3600,
        max_items: int = 2000,
    ) -> None:
        self.client = client
        self.embedder = embedder
        self.threshold = threshold
        self.ttl_s = ttl_s
        self.max_items = max_items

    @staticmethod
    def _prefix(data_version: str, scope: str) -> str:
        return f"kairos:cache:v1:{data_version}:{_hash(scope)}"

    def get(self, question: str, data_version: str, scope: str = "") -> dict[str, Any] | None:
        safe_question = redact_pii(question)
        vector = self.embedder.embed([safe_question])[0]
        prefix = self._prefix(data_version, scope)
        try:
            keys = self.client.zrevrange(f"{prefix}:index", 0, self.max_items - 1)
            if not keys:
                CACHE_HITS.labels("miss").inc()
                return None
            values = self.client.mget(keys)
            candidates: list[dict[str, Any]] = []
            for value in values:
                if value is None:
                    continue
                entry = json.loads(value)
                if frozenset(entry["entities"]) == entities(safe_question):
                    candidates.append(entry)
            if not candidates:
                CACHE_HITS.labels("miss").inc()
                return None
            similarities = np.array(
                [float(np.asarray(entry["vec"], dtype=float) @ vector) for entry in candidates]
            )
            best = int(np.argmax(similarities))
            if similarities[best] >= self.threshold:
                CACHE_HITS.labels("hit").inc()
                entry = candidates[best]
                return {
                    **entry["payload"],
                    "cache": {
                        "similarity": round(float(similarities[best]), 4),
                        "matched_question": entry["question"],
                    },
                }
        except Exception as exc:
            log.warning("redis cache read failed", fields={"error": type(exc).__name__})
        CACHE_HITS.labels("miss").inc()
        return None

    def put(
        self, question: str, data_version: str, payload: dict[str, Any], scope: str = ""
    ) -> None:
        safe_question = redact_pii(question)
        prefix = self._prefix(data_version, scope)
        key = f"{prefix}:{_hash(safe_question)}"
        entry = {
            "vec": self.embedder.embed([safe_question])[0].tolist(),
            "question": safe_question,
            "payload": payload,
            "entities": sorted(entities(safe_question)),
        }
        try:
            index = f"{prefix}:index"
            pipeline = self.client.pipeline()
            pipeline.set(key, json.dumps(entry), ex=self.ttl_s)
            pipeline.zadd(index, {key: time.time()})
            pipeline.zremrangebyrank(index, 0, -(self.max_items + 1))
            pipeline.expire(index, self.ttl_s)
            pipeline.execute()
        except Exception as exc:
            log.warning("redis cache write failed", fields={"error": type(exc).__name__})
