"""Redis-backed semantic cache shared by all replicas.

Key:   ``kairos:cache:v1:{data_version}:{scope_hash}:{question_hash}``  (JSON, with TTL)
Index: ``kairos:cache:v1:{data_version}:{scope_hash}:idx``  (list of question hashes, capped)

A new champion changes ``data_version``, so old entries are unreachable and expire by TTL.
Lookup reads at most ``max_per_scope`` entries. If Redis is down, ``get`` is a miss and
``put`` does nothing; the request never fails.
"""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

import numpy as np
import redis

from kairos.llm.cache import SemanticCache, entities
from kairos.llm.embeddings import Embedder
from kairos.observability import CACHE_HITS, get_logger

log = get_logger("kairos.cache")
PREFIX = "kairos:cache:v1"


def _h(text: str, n: int) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:n]


class RedisSemanticCache(SemanticCache):
    def __init__(self, embedder: Embedder, client: redis.Redis, threshold: float = 0.92,
                 ttl_s: float = 3600, max_per_scope: int = 200) -> None:
        super().__init__(embedder, threshold, ttl_s=ttl_s)
        self.client = client
        self.max_per_scope = max_per_scope

    def _base(self, data_version: str, scope: str) -> str:
        return f"{PREFIX}:{data_version}:{_h(scope, 16)}"

    def get(self, question: str, data_version: str, scope: str = "") -> dict[str, Any] | None:
        try:
            return self._get(question, data_version, scope)
        except (redis.RedisError, OSError) as e:
            log.warning("cache get failed; treating as a miss", fields={"error": str(e)})
            CACHE_HITS.labels("miss").inc()
            return None

    def _get(self, question: str, data_version: str, scope: str) -> dict[str, Any] | None:
        v = self.embedder.embed([question])[0]
        ents = sorted(entities(question))
        base = self._base(data_version, scope)
        ids = self.client.lrange(f"{base}:idx", 0, self.max_per_scope - 1)
        raw = self.client.mget([f"{base}:{i.decode() if isinstance(i, bytes) else i}" for i in ids]) if ids else []
        best_sim, best = -1.0, None
        for blob in raw:
            if blob is None:  # expired
                continue
            e = json.loads(blob)
            if e["entities"] != ents:
                continue
            vec = np.frombuffer(base64.b64decode(e["vec"]), dtype=np.float32)
            sim = float(vec @ v)
            if sim > best_sim:
                best_sim, best = sim, e
        if best is not None and best_sim >= self.threshold:
            CACHE_HITS.labels("hit").inc()
            return {**best["payload"], "cache": {"similarity": round(best_sim, 4),
                                                 "matched_question": best["question"]}}
        CACHE_HITS.labels("miss").inc()
        return None

    def put(self, question: str, data_version: str, payload: dict[str, Any], scope: str = "") -> None:
        try:
            v = np.asarray(self.embedder.embed([question])[0], dtype=np.float32)
            base = self._base(data_version, scope)
            qh = _h(question, 24)
            entry = {"question": question, "payload": payload, "entities": sorted(entities(question)),
                     "vec": base64.b64encode(v.tobytes()).decode()}
            ttl = max(1, round(self.ttl_s))
            pipe = self.client.pipeline()
            pipe.set(f"{base}:{qh}", json.dumps(entry, default=str), ex=ttl)
            pipe.lrem(f"{base}:idx", 0, qh)
            pipe.lpush(f"{base}:idx", qh)
            pipe.ltrim(f"{base}:idx", 0, self.max_per_scope - 1)
            pipe.expire(f"{base}:idx", ttl)
            pipe.execute()
        except (redis.RedisError, OSError) as e:
            log.warning("cache put failed; skipped", fields={"error": str(e)})
