# NEXUS AI Technical Architecture (synthetic)

## Components

The backend is a FastAPI modular monolith with nine bounded contexts. The
frontend is a Next.js dashboard. The database is SQLite for development and
PostgreSQL with pgvector for shared deployments.

## Ingestion

Upload, validation, extraction, chunking, embeddings and indexing run as one
pipeline. Each step records timing and status. A failed version never replaces
the last successful version.

## Retrieval

Dense retrieval uses cosine similarity over 384-dimensional vectors. Lexical
retrieval uses BM25. Results are fused with reciprocal rank fusion at k = 60.
Optional reranking is off by default.

## Generation

The orchestrator builds evidence, prompts the provider, parses citation markers
and validates them against the evidence. Provider failures degrade to a clear
message rather than an error page.

## Limits

The SQLite vector path performs cosine similarity in Python. The cross-encoder
reranker is optional. OpenTelemetry export is not configured by default.
