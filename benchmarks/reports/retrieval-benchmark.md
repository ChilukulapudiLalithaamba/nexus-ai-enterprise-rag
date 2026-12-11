# Retrieval benchmark report

Generated: 2026-12-11T17:26:09Z

Database: SQLite with exact cosine and Python BM25. Embedding provider:
deterministic hashing. These numbers describe a small local run; they are
not a production throughput claim.

## Strategy comparison (`nexus_demo`, k=3, 6 cases)

| Strategy | Recall@3 | nDCG@3 | MRR | Hit rate@3 | MAP@3 | Avg latency (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| Semantic only (cosine) | 1.0000 | 0.9167 | 0.8889 | 1.0000 | 0.8889 | 16.4 |
| Lexical only (BM25) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 11.6 |
| Hybrid (dense + lexical, RRF) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 23.7 |
| Hybrid + reranking | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 16.9 |
| Hybrid + multi-query | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 64.1 |

Best per metric: `{"hit_rate@3": "semantic_only", "latency_ms": "lexical_only", "map@3": "lexical_only", "mrr": "lexical_only", "ndcg@3": "lexical_only", "precision@3": "semantic_only", "recall@3": "semantic_only"}`.

Reranking requested but unavailable is reported as `reranked_results=false`.

## Scale test

| Documents | Ingest avg (ms) | Semantic avg (ms) | Lexical avg (ms) | Hybrid avg (ms) | Hybrid p95 (ms) | Hybrid+rerank avg (ms) | Max RSS (MB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | 127.7 | 131.5 | 102.2 | 214.6 | 325.9 | 235.7 | 180.6 |
| 100 | 159.1 | 860.7 | 618.5 | 1480.3 | 2022.1 | 1237.2 | 217.9 |
| 300 | 147.1 | 1643.8 | 1706.4 | 2998.5 | 3813.2 | 2494.4 | 244.5 |

SQLite scoring is in Python, so latency grows with the candidate window.
PostgreSQL with pgvector and GIN indexes was not available for this run.
