---
id: P1-01
title: Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only
priority: P1
phase: 2
source: PDF P1#1
status: DONE
depends_on: [P0-02]
adr: none
files:
  - src/kairos/rag/index.py
  - NEW src/kairos/rag/pg_index.py
  - src/kairos/bootstrap.py
  - src/kairos/config.py
  - src/kairos/cli.py
  - migrations/versions/*.py
  - docker-compose.test.yml
---

# P1-01 - Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only

> Priority P1 · Phase 2 · Source: PDF P1#1  
> Rules: [build rules](../04-build-rules.md) · [done](../05-definition-of-done.md) · [libraries](../10-ml-and-libraries.md)

## Why
After P0-02 the ledger and memory are on Postgres. The RAG index is still in-process. DuckDB should keep only analytics work.

## Current state (checked 2026-11-22)
If the code differs from this, the code wins. Adapt and carry on.

- `src/kairos/rag/index.py:~20-135` `HybridIndex` builds an in-process index from `rag/corpus/*.md` (`from_dir`). `bootstrap.py:~46` calls `HybridIndex.from_dir(embedder=embedder)`.
- Embeddings: `src/kairos/llm/embeddings.py` `HashingEmbedder` (56 lines).

## Goal
An `IndexStore` Protocol. Default: in-process index. Option: pgvector table with HNSW index plus the existing keyword part (hybrid retrieval stays, ADR-0011). Retrieval scoring is unchanged.

## Build steps
1. Add migration for `rag_chunks(tenant_id, doc, chunk_id, text, embedding vector, tsv)` with HNSW and GIN indexes.
2. Add NEW `src/kairos/rag/pg_index.py` implementing the same `search` API as `HybridIndex`.
3. Add `kairos index-docs` to load the corpus into Postgres.

## Libraries
PostgreSQL `pgvector` extension. `docker-compose.test.yml` uses the plain `postgres:16` image, so switch it to a pgvector image.

## Constraints
- Do not change corpus files or retrieval scoring defaults.

## Done when
- `PgIndex` implements the same `search` API; `kairos index-docs` loads the corpus.

## Deferred (not required to finish this task)
- Top-k parity test against the in-process index.
- Retrieval eval run.

## Notes
Built 2026-11-29: optional `PgIndex` maintains the existing RRF hybrid scoring
using pgvector HNSW and Postgres full-text ranks. `kairos index-docs` loads the
bundled corpus when `KAIROS_INDEX_BACKEND=postgres`. Service migration and parity
evaluation are not run.
