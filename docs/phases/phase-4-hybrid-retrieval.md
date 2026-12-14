# Phase 4 — Hybrid retrieval

## Objective

Find the right passages with both meaning and exact wording, and prove that
filters and tenants are respected.

## Problem being solved

Dense-only search misses rare names and codes; lexical-only misses paraphrase.
Production search needs both, plus a trustworthy ranking and diagnostics.

## Features implemented

* Embedding pipeline with provider abstraction and index status.
* Dense retrieval with cosine similarity.
* Lexical retrieval with BM25.
* Weighted reciprocal rank fusion.
* Diversification, parent expansion, multi-query expansion.
* Optional lexical or cross-encoder reranking.
* Metadata, document and date filters.
* Explanation, timings, candidate counts and warnings per result.
* Retrieval quality events and three-class feedback.

## Architecture and components

`embedding_service` stores vectors. `retrieval_service` has separate SQLite and
PostgreSQL retriever adapters behind one port, an engine that fuses and filters,
and a quality recorder.

## Backend implementation

`retrieval_service/application/engine.py` validates the strategy, runs the
requested retrievers, fuses with RRF, applies limits and returns a response with
scores and timings. PostgreSQL adapters use pgvector; SQLite uses a Python cosine
fallback.

## Frontend implementation

Search page and the retrieval results used by chat. Documents show index status.

## Database models and migrations

`embedding_records` (`0004`), `embedding_jobs`, `retrieval_quality_events` and
`retrieval_feedback` (`0006`).

## APIs involved

`/embeddings/*`, `/search`, `/retrieval/*`, `/retrieval/quality`,
`/retrieval/feedback`.

## Security and permissions

`search:execute`, `document:read`, `evaluation:read`. Every query carries tenant
filters; a workspace token cannot reach another workspace.

## Dependencies

pgvector client library; PostgreSQL server is optional and was not run.

## User-facing functionality

Search with scores and explanations; index status; quality summary.

## Input and output

Input: query, strategy, top_k, filters. Output: ranked results with dense,
lexical, fusion and optional rerank scores plus timings.

## How the feature connects to later phases

Generation consumes these results as evidence.

## How to run or test it

`python -m pytest tests/unit/test_retrieval_engine.py tests/integration/test_hybrid_retrieval.py tests/integration/test_retrieval_security.py -q`

## Verification status

Verified on SQLite. pgvector SQL and the cross-encoder reranker are not verified.

## Known limitations

SQLite vector search is a linear Python fallback, not an ANN index. The reranker
model is optional and absent by default.

## Related

* [Hybrid retrieval deep dive](../architecture/hybrid-retrieval.md)
* [Hybrid search feature](../features/hybrid-search.md)
* [Phase 5](phase-5-agentic-rag-and-human-approval.md)
