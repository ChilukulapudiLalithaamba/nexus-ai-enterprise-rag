# Hybrid retrieval, reranking and search (Phase 4, part 2)

This document describes the retrieval engine that sits on top of the Phase 3
chunks and the Phase 4 embedding index. It covers dense search, lexical search,
weighted RRF, reranking, filters, parent-child expansion, temporal search and
explainability. Answer generation is Phase 5.

## 1. Architecture

```mermaid
flowchart TD
    Q[User query] --> P[Query preprocessing<br/>normalize, terms, phrases]
    P --> M{Multi-query?}
    M -->|no| R1[One retrieval query]
    M -->|yes| R2[Original + keywords + clauses<br/>max 4, no invented words]
    R1 --> D[Dense retrieval<br/>cosine / pgvector]
    R1 --> L[Lexical retrieval<br/>FTS candidates + BM25]
    R2 --> D
    R2 --> L
    D --> F[Weighted RRF fusion]
    L --> F
    F --> DD[Content deduplication]
    DD --> DV[Diversification<br/>max per document]
    DV --> PE{Parent expansion?}
    PE -->|yes| PX[Attach parent section<br/>tenant-scoped, current version]
    PE -->|no| RK
    PX --> RK{Rerank?}
    RK -->|yes| RR[Lexical or cross-encoder reranker]
    RK -->|no| OUT
    RR -->|unavailable| OUT
    RR --> OUT[Rank, explain, format]
```

All tenant filtering happens inside SQL. The engine receives the authenticated
organization and workspace from the caller, never from a request body.

## 2. Dense retrieval

* Embeddings come from the persisted `document_chunks.embedding` column, which
  Phase 4 part 1 keeps in sync with `chunk_embeddings`.
* PostgreSQL uses the pgvector cosine operator `<=>` with the HNSW index.
* SQLite scores in Python over a bounded candidate window (default 2000 rows).
* `min_score` on a semantic search is a cosine floor, applied in SQL on
  PostgreSQL (`distance <= 1 - min_score`) and in Python on SQLite.
* Only the current version is searchable unless a filter says otherwise.
* Every hit carries document id, title, version, chunk id, page and section.

Dense scores are cosine similarity in `[0, 1]` for these providers, and are
always reported as `dense_score`.

Dense search only reads vectors stored for the configured model, model version
and dimension (`chunk_embeddings`). A model change therefore returns no dense
results until the workspace is re-indexed; incompatible vectors are never mixed.
On PostgreSQL the query-time `hnsw.ef_search` value comes from
`RETRIEVAL_HNSW_EF_SEARCH` (default 40).

## 3. Lexical retrieval and BM25

PostgreSQL full-text search selects candidates with `websearch_to_tsquery`, which
supports quoted phrases, `-` exclusion and `OR`. The GIN index on
`to_tsvector('english', content)` from migration `0001` is used.

`ts_rank_cd` is **not** BM25 and is not reported as BM25. Instead the candidate
window is rescored with Okapi BM25 (`k1 = 1.2`, `b = 0.75`) in
`application/bm25.py`:

```
score(d, q) = Σ_t idf(t) · tf(t,d)·(k1+1) / (tf(t,d) + k1·(1 − b + b·|d|/avgdl))
idf(t)     = ln(1 + (N − df(t) + 0.5) / (df(t) + 0.5))
```

Because the statistics are computed over the full-text candidate window rather
than the whole table, IDF is an approximation. This is stated in code and in the
response: the score is a real BM25 score over a bounded pool, not a claim about
the whole corpus.

Exact-match support:

* tokens keep internal `-`, `_`, `.` and `/`, so `SKU-4471`, `ERR_CONN_7781` and
  `v1.2.3` stay one token,
* quoted phrases get an explicit phrase check and a small bonus,
* identifier-like query terms that occur verbatim get a small bonus,
* matched terms and phrases are returned for explainability.

Lexical scores are unbounded positive numbers and are reported as `sparse_score`.

## 4. Hybrid fusion (RRF)

```mermaid
flowchart LR
    D1[Dense list<br/>rank 1..n] --> S[Σ weight / (k + rank)]
    L1[Lexical list<br/>rank 1..n] --> S
    S --> M[Merged list]
    M --> T[Top candidates]
```

`RRF_score(d) = Σ 1 / (k + rank_i(d))`, with configurable `k`
(`RETRIEVAL_RRF_K`, default 60) and optional per-list weights
(`RETRIEVAL_DENSE_WEIGHT`, `RETRIEVAL_LEXICAL_WEIGHT`, default 1.0).

A chunk missing from one list adds nothing for that list, which is correct RRF
behaviour. Chunks found by both lists win, and both original scores are kept.

Strategies:

| Strategy | Dense | Lexical | Fusion |
| --- | --- | --- | --- |
| `semantic_only` (legacy `dense`) | yes | no | none |
| `lexical_only` (legacy `sparse`) | no | yes | none |
| `hybrid` | yes | yes | weighted RRF |

When several queries run (multi-query mode), every query produces a dense and a
lexical list, and all lists are fused with the same weights.

## 5. Reranking

`application/reranking.py` provides one protocol and three implementations:

| Mode | Model | Cost | Behaviour |
| --- | --- | --- | --- |
| `none` | — | 0 | Keeps fused order |
| `lexical` | — | 0 | Blends term coverage with the fused score |
| `cross_encoder` | `cross-encoder/ms-marco-MiniLM-L-6-v2` (~90 MB) | CPU | Scores query/chunk pairs |

The cross-encoder is optional. It loads on first use, only when selected. When
`sentence-transformers` is missing or the model cannot load, the engine keeps the
fused ranking, returns a `reranker_unavailable` warning and reports
`reranked: false`. Search never fails because of the reranker.

`rerank_score` is separate from `dense_score`, `sparse_score` and `rrf_score`.
`scores` in the response keep their original meaning.

If the reranker has a threshold (`RERANKER_THRESHOLD`) and no candidate passes
it, the response is empty with the warning `reranker_threshold_filtered_all`
instead of silently returning unrelated text.

## 6. Query understanding and rewriting

`application/query.py` is deterministic and runs without a model:

* whitespace normalization and a 2000-character limit,
* validation raises `422 empty_query`,
* term extraction without stopwords,
* quoted phrase extraction,
* clause decomposition on `;`, `?` and `and`,
* multi-query mode: original, keywords and up to two clauses, capped at
  `RETRIEVAL_MAX_QUERIES` (default 4),
* the original query is always the first retrieval query.

An optional expansion hook accepts a local model, ignores errors and rejects junk
output. No synonyms or facts are invented by the built-in path.

## 7. Metadata filtering

Filters compile to SQL and apply identically to dense and lexical retrieval:

| Filter | Maps to |
| --- | --- |
| `document_ids` | `document_chunks.document_id` |
| `mime_types` | `documents.mime_type` |
| `uploaded_after` / `uploaded_before` | `documents.created_at` (upload time) |
| `modified_after` / `modified_before` | `documents.updated_at` (record change time) |
| `page_numbers` | `document_chunks.page_number` |
| `sections` | `section_heading` or `section`, case-insensitive |
| `author` | `doc_metadata.original.author` |
| `custom` | `doc_metadata.custom.<key>` |
| `version_policy` / `document_version` | `document_versions.is_current` / `version` |

Invalid filters are rejected with `422`: bad timestamps, page `0`, a specific
version without a number, unknown keys, oversized custom metadata.

## 8. Parent-child retrieval

When `expand_parents` is on:

1. children are ranked as usual (precise matching),
2. the parent chunk is loaded with a query restricted to the caller's
   organization, workspace, current version and non-archived documents,
3. the parent text is attached as `parent_content` (bounded by
   `RETRIEVAL_MAX_PARENT_CHARS`, default 4000),
4. only the best-ranked child of one parent is kept, because the parent context
   is then identical,
5. the child keeps its own score, so relevance stays precise.

Expansion cannot read another tenant's parent: the id is checked against the
authorised workspace inside the SQL statement.

## 9. Multi-document and diversification

`application/diversify.py`:

* removes identical text (parents are never merged with their children),
* caps hits per document at `max_per_document` (request or
  `RETRIEVAL_MAX_PER_DOCUMENT`, default 2),
* fills spare slots from the overflow so a small corpus still returns results,
* groups results by document for callers that need source grouping.

Set `diversify: false` when a single long document is expected to dominate.

## 10. Temporal retrieval

Three different times are kept apart and returned in
`explanation.temporal`:

| Field | Meaning | Source |
| --- | --- | --- |
| `uploaded_at` | when the file was uploaded | `documents.created_at` |
| `version_created_at` | when the stored version was created | `document_versions.created_at` |
| `file_modified_at` | the file's own modification property | `doc_metadata.original.modified_at` |
| `content_dates` | dates extracted from the content | not extracted; always `[]` |

The platform does not invent effective dates or validity periods. Historical
search uses `version_policy: "all"`; latest-only is the default (`"current"`).

## 11. Score interpretation

| Field | Range | Meaning |
| --- | --- | --- |
| `dense_score` | 0..1 | cosine similarity |
| `sparse_score` | ≥ 0 | BM25 over the candidate window, plus small exact-match bonuses |
| `rrf_score` | > 0, small | `Σ weight/(k+rank)`; comparable only inside one response |
| `rerank_score` | model-specific | cross-encoder logit, or blended coverage for the lexical reranker |
| `score` | depends on strategy | the fused (or single-strategy) score used for ordering |

`explanation.reason` is built from these numbers and the real filters. It never
claims a match that did not happen.

## 12. API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/search` | Original path, hybrid by default |
| `POST` | `/api/v1/retrieval/search` | Same body, explicit options |
| `POST` | `/api/v1/retrieval/semantic` | Forces `semantic_only` |
| `POST` | `/api/v1/retrieval/lexical` | Forces `lexical_only` |
| `POST` | `/api/v1/retrieval/hybrid` | Forces `hybrid` |
| `GET` | `/api/v1/retrieval/strategies` | Available strategies and aliases |
| `GET` | `/api/v1/retrieval/health` | Backend, reranker, embedding model and index diagnostics |
| `POST` | `/api/v1/retrieval/feedback` | Relevance feedback (`relevant` / `partially_relevant` / `not_relevant`) |
| `GET` | `/api/v1/retrieval/quality` | Quality summary for a time window |
| `GET` | `/api/v1/retrieval/feedback/export` | Anonymized feedback export |

Request example:

```json
{
  "query": "which error code appears when the gateway fails",
  "strategy": "hybrid",
  "top_k": 5,
  "rerank": false,
  "multi_query": false,
  "expand_parents": true,
  "diversify": true,
  "max_per_document": 2,
  "filters": {
    "mime_types": ["text/plain"],
    "uploaded_after": "2026-01-01T00:00:00Z",
    "version_policy": "current"
  }
}
```

One search must finish within `RETRIEVAL_TIMEOUT_SECONDS` (default 10 s). A slow
search returns `503` with code `search_timeout` instead of hanging. Every search
also writes one quality event: strategy, counts, latency, warnings, and a query
fingerprint — never the query text. See
[retrieval-evaluation.md](retrieval-evaluation.md).

The response reports `original_query`, `processed_query` and `query_expansions`.
Response fields per result: `chunk_id`, `document_id`, `document_title`,
`document_version`, `ordinal`, `page_number`, `section_heading`, `content`,
`parent_content`, `retrieval_method`, `dense_score`, `sparse_score`,
`rrf_score`, `rerank_score`, `final_rank`, `explanation`.

The response also reports `timings` (preprocessing, dense, lexical, fusion,
expansion, rerank, total), `candidate_counts`, `queries`, `applied_filters`,
`warnings` and `reranked`.

## 13. Windows PowerShell setup

```powershell
cd C:\path\to\nexus-ai-enterprise-rag
.\.venv\Scripts\Activate.ps1

# Optional cross-encoder (about 90 MB, CPU-only)
pip install sentence-transformers
$env:RERANKER_MODE = "cross_encoder"
$env:RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
$env:RERANKER_DEVICE = "cpu"

# Hybrid defaults
$env:RETRIEVAL_RRF_K = "60"
$env:RETRIEVAL_CANDIDATE_LIMIT = "2000"
$env:RETRIEVAL_DENSE_WEIGHT = "1.0"
$env:RETRIEVAL_LEXICAL_WEIGHT = "1.0"
$env:RETRIEVAL_MAX_QUERIES = "4"

python scripts\dev_api.py
```

Query example:

```powershell
$body = @{ query = "SKU-4471"; strategy = "lexical_only"; top_k = 5 } | ConvertTo-Json
Invoke-RestMethod -Method Post "$base/retrieval/search" -Headers $headers `
  -ContentType application/json -Body $body
```

## 14. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `reranker_unavailable` warning | `sentence-transformers` missing or model failed | `pip install sentence-transformers`, or `RERANKER_MODE=lexical` |
| `reranker_threshold_filtered_all` | threshold too high | lower `RERANKER_THRESHOLD` |
| `422 empty_query` | whitespace-only query | send real text |
| Lexical finds nothing | all query words are stopwords | add a distinctive term |
| Only one document in results | diversification cap | `diversify: false` or raise `max_per_document` |
| Slow SQLite searches | Python scoring over 2000 candidates | lower `RETRIEVAL_CANDIDATE_LIMIT`; use PostgreSQL |
| `dense_retrieval_failed` warning | embedding provider down | check `/api/v1/embeddings/health` |

## 15. Verification status

Verified with SQLite: dense, lexical, hybrid RRF, BM25 ordering, filters, version
filters, parent expansion, diversification, multi-query, reranker failure
fallback, tenant isolation and the API.

Not verified here: PostgreSQL full-text search and pgvector ANN queries, because
no PostgreSQL server was available. The PostgreSQL SQL is written and compiled,
but not executed against a real server. The cross-encoder was not executed
because `sentence-transformers` is not installed in this environment.
