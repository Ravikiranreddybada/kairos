"""Postgres/pgvector implementation of the hybrid RAG search interface."""
from __future__ import annotations

from kairos.llm.embeddings import Embedder
from kairos.rag.index import Chunk, Hit, _sanitize


class PgIndex:
    def __init__(self, dsn: str, tenant_id: str, embedder: Embedder, rrf_k: int = 60) -> None:
        self.dsn, self.tenant_id, self.embedder, self.rrf_k = dsn, tenant_id, embedder, rrf_k

    def load(self, chunks: list[Chunk]) -> int:
        from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction
        pool = acquire_pool(self.dsn)
        try:
            with tenant_transaction(pool, self.tenant_id) as conn:
                conn.execute("DELETE FROM rag_chunks")
                for c in (_sanitize(chunk) for chunk in chunks):
                    vector = "[" + ",".join(map(str, self.embedder.embed([c.text])[0])) + "]"
                    conn.execute("INSERT INTO rag_chunks (tenant_id, doc, chunk_id, section, text, embedding, untrusted) VALUES (current_setting('kairos.tenant_id'), %s, %s, %s, %s, %s::vector, %s)", [c.source, c.id, c.section, c.text, vector, c.untrusted])
        finally:
            release_pool(pool)
        return len(chunks)

    def search(self, query: str, k: int = 4, candidates: int = 20, include_untrusted: bool = True) -> list[Hit]:
        from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction
        vector = "[" + ",".join(map(str, self.embedder.embed([query])[0])) + "]"
        pool = acquire_pool(self.dsn)
        try:
            with tenant_transaction(pool, self.tenant_id) as conn:
                allowed = "" if include_untrusted else "AND NOT untrusted"
                lex = conn.execute(f"SELECT chunk_id, doc, section, text, untrusted, row_number() OVER (ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('simple', %s)) DESC) - 1 rank FROM rag_chunks WHERE tsv @@ websearch_to_tsquery('simple', %s) {allowed} ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('simple', %s)) DESC LIMIT %s", [query, query, query, candidates]).fetchall()
                dense = conn.execute(f"SELECT chunk_id, doc, section, text, untrusted, row_number() OVER (ORDER BY embedding <=> %s::vector) - 1 rank FROM rag_chunks WHERE true {allowed} ORDER BY embedding <=> %s::vector LIMIT %s", [vector, vector, candidates]).fetchall()
        finally:
            release_pool(pool)
        fused: dict[str, tuple[Chunk, float, dict[str, int]]] = {}
        for rows, label in ((lex, "bm25"), (dense, "dense")):
            for chunk_id, doc, section, text, untrusted, rank in rows:
                current = fused.get(chunk_id, (Chunk(chunk_id, doc, section, text, bool(untrusted)), 0.0, {"bm25": -1, "dense": -1}))
                current[2][label] = int(rank)
                fused[chunk_id] = (current[0], current[1] + 1 / (self.rrf_k + int(rank) + 1), current[2])
        return [Hit(chunk, round(score, 5), ranks) for chunk, score, ranks in sorted(fused.values(), key=lambda value: -value[1])[:k]]
