# ADR 0004 — SQLite as a development and CI database

Status: accepted (2026-12-10)

## Context

PostgreSQL is the production target, but the laptop has no Docker and may not
have a database server installed. CI should not need a service container for a
unit test run.

## Decision

Keep one set of SQLAlchemy models that runs on both dialects:

* `sa.Uuid` for portable UUIDs.
* `EmbeddingVector` maps to `vector(384)` on PostgreSQL and JSON elsewhere.
* Retrieval has dialect-specific adapters (pgvector/FTS vs Python cosine/BM25).
* The Alembic migration installs the extension and PG-only indexes conditionally.

## Consequences

* `pip install` + `pytest` works with zero setup.
* Some behaviour differs: no ANN index, Python scoring, no `ts_rank_cd`. The
  health payload and search `stats.backend` expose which path is active.
* SQLite write concurrency is limited; audit writes reuse the caller's session to
  avoid lock contention.
