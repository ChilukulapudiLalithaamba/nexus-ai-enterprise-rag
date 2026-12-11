# Phase 4 acceptance matrix

Checked on 2026-12-11 on the SQLite development path. `NOT VERIFIED` means the
code exists but the required dependency was not available, so no claim is made.

| # | Capability | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Local embedding generation | PASS | Hashing provider, `tests/unit` and `tests/integration/test_embedding_index.py` |
| 2 | Embedding provider abstraction | PASS | `nexus_ai_core.embeddings` ports and adapters |
| 3 | Embedding persistence | PASS | `chunk_embeddings`, unique constraint, tests |
| 4 | pgvector integration | NOT VERIFIED | SQL and migration are written; no PostgreSQL server here |
| 5 | Vector indexing (HNSW/IVFFlat) | NOT VERIFIED | Index DDL compiled, not executed against PostgreSQL |
| 6 | Re-indexing | PASS | `/documents/{id}/reindex`, embedding jobs, tests on SQLite |
| 7 | Dense retrieval | PASS | Cosine over stored vectors, model/version scoped |
| 8 | Lexical retrieval | PASS | FTS candidates (PostgreSQL) / ORM candidates (SQLite) |
| 9 | BM25-style retrieval | PASS | Real Okapi BM25; `ts_rank_cd` is not reported as BM25 |
| 10 | Hybrid retrieval | PASS | Weighted RRF over dense and lexical lists |
| 11 | RRF | PASS | Unit tests for rank, k, weights and missing documents |
| 12 | Cross-encoder reranking | NOT VERIFIED | `sentence-transformers` not installed; lexical reranker and fallback are tested |
| 13 | Query rewriting | PASS | Deterministic preprocessing and variants |
| 14 | Multi-query retrieval | PASS | Multiple queries fused with RRF |
| 15 | Metadata filtering | PASS | Filter tests on both strategies and invalid filters |
| 16 | Parent-child retrieval | PASS | Parent context attached within the tenant |
| 17 | Multi-document retrieval | PASS | Dedupe, per-document cap, overflow fill |
| 18 | Temporal retrieval | PASS | Upload, version and file times kept separate; no invented dates |
| 19 | Result explainability | PASS | Scores, ranks, filters, matched terms, reason |
| 20 | Precision@K | PASS | Exact formula with K denominator |
| 21 | Recall@K | PASS | Exact set intersection |
| 22 | MRR | PASS | 1 / first relevant rank |
| 23 | nDCG@K | PASS | Graded relevance, log2 discount |
| 24 | Hit Rate@K | PASS | Per-case 0/1, undefined cases skipped |
| 25 | Retrieval benchmarking | PASS | `scripts/benchmark_retrieval.py`, stored reports |
| 26 | Feedback capture | PASS | Three ratings, tenant-checked targets, export |
| 27 | Quality monitoring | PASS | Event table, summary endpoint, metrics counters |
| 28 | Tenant isolation | PASS | API tests for search, filters, parents and feedback |
| 29 | Security testing | PASS | Injection, limits, unauthenticated access, leakage checks |
| 30 | Documentation | PASS | Architecture, API, security, benchmark report, this matrix |

## Not claimed

* PostgreSQL and pgvector performance.
* Cross-encoder quality or latency.
* Ollama model quality.
* Production throughput or scale.
* That hybrid search beats lexical or semantic search on a large corpus. The
  demo dataset is too small to support that claim.
