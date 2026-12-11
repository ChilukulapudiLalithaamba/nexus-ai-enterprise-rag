# Retrieval benchmark report

Generated: 2026-12-11T04:56:53Z

Database: SQLite with exact cosine and Python BM25. Embedding provider:
deterministic hashing. These numbers describe a small local run; they are
not a production throughput claim.

## Strategy comparison (`nexus_demo`, k=3, 6 cases)

| Strategy | Recall@3 | nDCG@3 | MRR | Hit rate@3 | MAP@3 | Avg latency (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| Semantic only (cosine) | 1.0000 | 0.9167 | 0.8889 | 1.0000 | 0.8889 | 4.8 |
| Lexical only (BM25) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 3.5 |
| Hybrid (dense + lexical, RRF) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 7.3 |
| Hybrid + reranking | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 5.9 |
| Hybrid + multi-query | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 28.0 |

Best per metric: `{"hit_rate@3": "semantic_only", "latency_ms": "lexical_only", "map@3": "lexical_only", "mrr": "lexical_only", "ndcg@3": "lexical_only", "precision@3": "semantic_only", "recall@3": "semantic_only"}`.

Reranking requested but unavailable is reported as `reranked_results=false`.

## Scale test

| Documents | Ingest avg (ms) | Semantic avg (ms) | Lexical avg (ms) | Hybrid avg (ms) | Hybrid p95 (ms) | Hybrid+rerank avg (ms) | Max RSS (MB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | 46.2 | 76.2 | 63.6 | 140.4 | 174.6 | 117.9 | 141.0 |
| 100 | 47.3 | 325.5 | 350.9 | 667.5 | 791.6 | 681.9 | 179.4 |
| 300 | 51.8 | 799.4 | 866.1 | 1675.1 | 1725.0 | 1662.5 | 201.2 |

SQLite scoring is in Python, so latency grows with the candidate window.
PostgreSQL with pgvector and GIN indexes was not available for this run.
