# Retrieval evaluation, explainability and quality

Phase 4 part 3 adds measurement to the retrieval engine. The goal is not to
claim that one strategy is best. The goal is to make the quality of a
configuration visible, reproducible and comparable.

## Evaluation lifecycle

```mermaid
flowchart LR
    D[Labelled dataset<br/>benchmarks/datasets] --> L[Load and validate]
    L --> R1[Run strategy A]
    L --> R2[Run strategy B]
    L --> R3[Run strategy C]
    R1 --> M[Per-case metrics]
    R2 --> M
    R3 --> M
    M --> A[Aggregate by strategy]
    A --> C[Comparison report]
    C --> J[Stored run + JSON report]
    J --> H[Human review]
    H --> D
```

Every run uses the same dataset, the same index and the same `top_k`. A report
that changes two of those at once is not comparable.

## Dataset format

```json
{
  "name": "nexus_demo",
  "version": "1.1.0",
  "cases": [
    {
      "id": "retention-window",
      "question": "How long are customer documents retained after upload?",
      "expected_answer": "Customer documents are retained for 365 days after upload.",
      "relevant_chunk_ids": [],
      "relevant_document_titles": ["retention-policy"],
      "relevance_grades": {"retention-policy": 3},
      "expected_metadata": {"topic": "retention"},
      "tags": ["retention"]
    }
  ]
}
```

* `relevant_chunk_ids` takes priority when chunk ids are stable.
* Otherwise `relevant_document_titles` labels relevance at document level.
* `relevance_grades` adds graded relevance (`0` irrelevant, `1` partly, `3`
  directly answers). Graded labels feed nDCG.
* `expected_metadata` is descriptive only and does not affect scoring.
* Organization and workspace are **not** in the file. The caller's authenticated
  workspace is the scope, so one dataset works for every tenant.

## Metrics and formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| Precision@K | `relevant in top K / K` | K is the requested depth, even when fewer results return |
| Recall@K | `relevant in top K / total relevant` | Total relevant comes from the labels |
| MRR | `mean(1 / rank of first relevant)` | 0 when no relevant result exists |
| nDCG@K | `DCG@K / IDCG@K`, `DCG = Σ grade / log2(i + 1)` | Graded relevance when provided |
| Hit Rate@K | `cases with at least one relevant in top K / cases` | Per case 0 or 1 |
| MAP@K | `Σ precision@i at relevant hits / min(|relevant|, K)` | AP per case, averaged |

Empty results are scored as zero, not as perfect. A query **without any labelled
relevant item** makes every metric undefined for that case: the report marks
`metrics_defined: false`, counts `cases_without_relevance`, and the average skips
the case instead of counting it as a failure or a success.

No confidence percentage is produced anywhere. Dense scores are cosine
similarities and are never described as probabilities.

## Strategy comparison

`POST /api/v1/evaluation/compare` runs five strategies over one dataset:

| Name | Behaviour |
| --- | --- |
| `semantic_only` | Dense cosine only |
| `lexical_only` | Full-text candidates with BM25 |
| `hybrid` | Weighted RRF fusion |
| `hybrid_rerank` | Hybrid, then the configured reranker |
| `hybrid_multi_query` | Hybrid with rule-based query variants |

The report contains per-strategy metrics, per-case rows, average and p95 latency,
average dense/lexical candidate counts, reranking overhead, `reranked_results`
(whether a reranker actually scored anything) and a `best_by_metric` map. The
map is descriptive for this corpus only; it is not a recommendation.

Runs are stored as `strategy="comparison"` in `evaluation_runs`, so the history
is queryable like any other run.

### Measured comparison

From `scripts/benchmark_retrieval.py` on 2026-12-11, `nexus_demo` (6 cases, 3 seed
documents, k=3, SQLite, hashing embeddings):

| Strategy | Recall@3 | nDCG@3 | MRR | Hit rate@3 | MAP@3 | Avg latency |
| --- | --- | --- | --- | --- | --- | --- |
| Semantic only | 1.0000 | 0.9167 | 0.8889 | 1.0000 | 0.8889 | 4.8 ms |
| Lexical only (BM25) | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 3.5 ms |
| Hybrid RRF | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 7.3 ms |
| Hybrid + rerank requested | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 5.9 ms |
| Hybrid + multi-query | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 28.0 ms |

The dataset is tiny. At this size lexical, hybrid and multi-query tie, so **this
run does not show that hybrid search is better**. It shows that the framework
ranks the same strategies and reports honest numbers. The reranker was not
installed, so its row reports `reranked_results: false` and the fused order.

### Scale test

| Documents | Ingest avg | Semantic avg | Lexical avg | Hybrid avg | Hybrid p95 | Max RSS |
| --- | --- | --- | --- | --- | --- | --- |
| 20 | 46.2 ms | 76.2 ms | 63.6 ms | 140.4 ms | 174.6 ms | 141 MB |
| 100 | 47.3 ms | 325.5 ms | 350.9 ms | 667.5 ms | 791.6 ms | 179 MB |
| 300 | 51.8 ms | 799.4 ms | 866.1 ms | 1675.1 ms | 1725.0 ms | 201 MB |

SQLite scores candidates in Python, so cost grows with corpus size. These numbers
do **not** describe pgvector or a production load test.

## Explainability

Each result carries `explanation` plus the raw scores:

* original and normalized query (`original_query`, `processed_query`),
* query variants used (`query_expansions`),
* strategy, dense score, lexical score, RRF score, reranker score,
* final rank, document, version, page, section,
* applied filters and matched terms/phrases,
* a short `reason` built only from those values.

No score is converted into a "confidence %". Cosine similarity is reported as a
cosine similarity.

## Quality monitoring and feedback

Every search writes one row to `retrieval_events`:

* organization, workspace, user (the row is tenant-scoped),
* strategy, status, error type,
* fingerprint and length of the query (**never the query text**),
* result count, candidate count, latency and per-stage latency, reranked flag,
* warnings.

`GET /api/v1/retrieval/quality?window_days=7` returns request count, empty-result
rate, average result count, average and p95 latency, dense/lexical/rerank
latency, strategy usage, failures, feedback counts, and the latest evaluation
metrics. Recording an event is best effort: a failure to record never changes a
search result.

Feedback uses three classes only: `relevant`, `partially_relevant`,
`not_relevant`. It can point at a chunk, a document or a retrieval event, and the
target must belong to the caller's workspace. Feedback is stored for evaluation;
it does **not** retrain any model in this phase.

`GET /api/v1/retrieval/feedback/export` returns anonymized rows: rating, strategy,
result count, latency, whether a chunk or document was attached, and the day.
Tenant, user, document, chunk and query identifiers are removed. It requires
`evaluation:read`.

## Security model

Tested in `tests/integration/test_retrieval_security.py`:

| Risk | Control |
| --- | --- |
| Cross-organization search | `organization_id` and `workspace_id` come from the token, never from the body |
| Document filter abuse | a document id from another tenant matches nothing |
| Parent expansion leak | parent lookup is tenant-scoped and current-version only |
| Cross-tenant feedback | target ids are checked against the caller's workspace; 404 otherwise |
| Query/filter injection | bound parameters only; injection strings return empty results, not errors |
| Oversized queries | 2000 characters, `top_k` ≤ 50, `candidate_limit` ≤ 500 |
| Expensive searches | per-search timeout, bounded candidate windows, capped rerank candidates |
| Metadata leakage | responses contain no tenant ids, storage paths or SQL errors |
| Quality data leakage | summaries and exports are tenant-scoped; no query text is stored |

## Reproducing the results

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "packages/common;packages/contracts;packages/security;packages/observability;packages/ai-core;services/api-gateway;services/identity-service;services/document-service;services/ingestion-service;services/embedding-service;services/retrieval-service;services/ai-orchestrator;services/generation-service;services/evaluation-service;services/audit-service;."
python scripts\benchmark_retrieval.py
```

The script writes `benchmarks/reports/retrieval-benchmark.json` and `.md`.

Evaluate through the API:

```powershell
$body = '{"dataset_name":"nexus_demo","top_k":3}'
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/evaluation/compare `
  -Headers @{ Authorization = "Bearer $token" } -ContentType application/json -Body $body
```

## Limitations

* The demo dataset has three documents and six questions.
* No statistical significance test; a difference of one case is noise.
* Graded labels exist only at document level.
* Metrics depend on the embedding model and chunking; a model change needs a
  re-index and a new run.
* pgvector and the cross-encoder were not executable in the audit environment.
