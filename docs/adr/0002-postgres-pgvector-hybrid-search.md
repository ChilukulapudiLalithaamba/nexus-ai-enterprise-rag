# ADR 0002 — PostgreSQL + pgvector with full-text search instead of a separate vector database

Status: accepted (2026-12-10)

## Context

Hybrid search needs dense vectors and keyword scoring. Qdrant and OpenSearch add
two more servers to run, back up and secure.

## Decision

Use PostgreSQL 16 with the `vector` extension (HNSW cosine index) and
`to_tsvector` / `ts_rank_cd` for sparse search. Fuse results with Reciprocal Rank
Fusion (`k=60`). Keep `Retriever` as a protocol so Qdrant or OpenSearch can be
added later without touching call sites.

## Consequences

* One datastore: one backup, one connection pool, transactional consistency
  between documents and embeddings.
* HNSW tuning (m, ef_construction) is deferred; defaults are fine below ~1 M
  vectors.
* Keyword search uses the `english` configuration only; other languages need a
  configuration change.
* SQLite cannot do ANN, so development uses an exact cosine scan over at most
  2 000 candidates; this is documented and clearly not production.
