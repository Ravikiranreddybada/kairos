---
id: P1-01
title: Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only
priority: P1
phase: 2
source: PDF P1#1
status: TODO
depends_on: [P0-02]
effort: 3d
adr: none
allowed:
  - src/kairos/rag/index.py
  - NEW src/kairos/rag/pg_index.py
  - src/kairos/bootstrap.py
  - src/kairos/config.py
  - src/kairos/cli.py
  - migrations/versions/*.py
  - NEW tests/service/test_pg_index.py
  - NEW tests/unit/test_index_contract.py
tests:
  - .venv/bin/pytest tests/unit/test_index_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_index.py -q
verify:
  - .venv/bin/pytest tests/unit/test_index_contract.py -q
  - .venv/bin/pytest -m service tests/service/test_pg_index.py -q
  - .venv/bin/kairos eval --gate
---

# P1-01 - Postgres + pgvector for ledger, memory and RAG index; DuckDB analytics only

> Read first: [AGENTS.md](../../../AGENTS.md), [04-agent-guardrails.md](../04-agent-guardrails.md),
> [05-definition-of-done.md](../05-definition-of-done.md). Work on this task only.
> Priority P1 · Phase 2 · Effort 3d · Audit source: PDF P1#1

## Why
After P0-02 the ledger and memory are on Postgres. The RAG index is still in-process. DuckDB should keep only analytics work.

## Current state (checked 2026-11-22)
- `src/kairos/rag/index.py:~20-135` `HybridIndex` builds an in-process index from `rag/corpus/*.md` (`from_dir`). `bootstrap.py:~46` calls `HybridIndex.from_dir(embedder=embedder)`.
- Embeddings: `src/kairos/llm/embeddings.py` `HashingEmbedder` (56 lines).

Re-check before you trust the list above. Run these. If the output differs, STOP and write the
difference in [QUESTIONS.md](../QUESTIONS.md):
```bash
sed -n 1,60p src/kairos/rag/index.py
grep -n 'class ' src/kairos/llm/embeddings.py
```

## Goal
An `IndexStore` Protocol. Default: in-process index. Option: pgvector table with HNSW index plus the existing keyword part (hybrid retrieval stays, ADR-0011). Retrieval eval (`retrieval_hit_rate >= 0.90`) is unchanged.

## Steps (do them in order)
1. Add migration for `rag_chunks(tenant_id, doc, chunk_id, text, embedding vector, tsv)` with HNSW and GIN indexes.
2. Add NEW `src/kairos/rag/pg_index.py` implementing the same `search` API as `HybridIndex`.
3. Add `kairos index-docs` to load the corpus into Postgres.
4. Test: same top-k for the golden retrieval cases on both indexes (service test).

## Do not
- Default `make check` must stay offline: no Postgres, Redis, S3, network, or API key.
- Do not change corpus files or retrieval scoring defaults.
- Touch any file outside the `allowed` list in the front matter.
- Edit `src/kairos/evals/thresholds.json`. Add skips, xfails, `# type: ignore`, or TODO markers.

## Tests to add (must FAIL before the change)
- `.venv/bin/pytest tests/unit/test_index_contract.py -q`: contract on the in-process index.
- `.venv/bin/pytest -m service tests/service/test_pg_index.py -q`: pgvector index returns the same top-1 for the golden retrieval questions.

## Verify
`taskctl verify P1-01` runs `make check` first, then every command in the front matter `verify:` list.
Extra checks: `.venv/bin/kairos eval --gate`

**Needs Docker** (service tests: Postgres, Redis, MinIO). Give this task to the agent that has Docker (`docker --version`). If Docker is missing, BLOCK the task. Do not skip the tests.

## Done when
- Retrieval metrics unchanged.
- Evidence pasted.

## Evidence (paste real output only; leave empty until you have it)
```text
commit:
taskctl red:    (paste the "Red check ok" line)
taskctl verify: (paste the "VERIFY PASSED -> evidence/..." line)
git diff --stat base..HEAD:
```
