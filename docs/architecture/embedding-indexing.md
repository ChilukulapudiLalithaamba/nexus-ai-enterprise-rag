# Embedding and vector indexing (Phase 4)

This document describes how NEXUS AI turns Phase 3 chunks into stored vectors, how
the vectors are versioned, and how the index is kept clean. It does not describe
search orchestration, fusion or reranking: that is Phase 5.

## 1. Scope

In scope:

* a provider interface with local and Ollama backends,
* text normalization, batching, retries and vector validation,
* a versioned embedding record per chunk,
* a PostgreSQL + pgvector index (HNSW by default),
* embedding jobs with status, retry and failure recovery,
* tenant-scoped reads and writes.

Out of scope: BM25 orchestration, Reciprocal Rank Fusion, cross-encoder reranking,
multi-query retrieval, answer generation and agents.

## 2. Pipeline position

```mermaid
flowchart TD
    A[Phase 3: upload and extract] --> B[Chunking]
    B --> C[Persist document_chunks]
    C --> D[Embedding generation]
    D --> E{Batch and validate}
    E -->|invalid| F[Fail the ingestion step<br/>keep last good version]
    E -->|valid| G[chunk_embeddings<br/>versioned records]
    G --> H[document_chunks.embedding<br/>search-ready copy]
    G --> I[embedding_indexes<br/>status and counts]
    H --> J[(pgvector HNSW<br/>vector 384 cosine)]
    K[Embedding job<br/>re-index or rebuild] --> D
    L[Purge<br/>superseded versions] --> G
```

`chunk_embeddings` is the record of truth: it stores the model, model version,
dimension, checksum and timestamps. `document_chunks.embedding` stays as a
search-ready copy so the existing v1 retrievers work without a rewrite. Both are
written from the same vector in the same transaction.

## 3. Provider architecture

```mermaid
classDiagram
    class EmbeddingProvider {
        +str name
        +str version
        +str model
        +int dimensions
        +embed_documents(texts)
        +embed_query(text)
        +health()
        +list_models()
        +ensure_model()
    }
    class HashingEmbeddingProvider
    class SentenceTransformerEmbeddingProvider
    class OllamaEmbeddingProvider
    EmbeddingProvider <|-- HashingEmbeddingProvider
    EmbeddingProvider <|-- SentenceTransformerEmbeddingProvider
    EmbeddingProvider <|-- OllamaEmbeddingProvider
```

`EmbeddingBatcher` sits above the provider. Every caller uses it, so ingestion,
re-indexing and jobs share one set of rules: normalize, reject blank text, split
into batches, retry transient failures with exponential backoff, validate the
length and finiteness of each vector.

`EmbeddingProvider.version` identifies the embedding configuration. A stored
vector is only reusable when provider, model and version all match, so bumping
`version` forces a rebuild.

## 4. Model selection

| Model | Provider | Dimensions | Size | License | Fit |
| --- | --- | --- | --- | --- | --- |
| `hashing-lexical` | built-in | 384 | 0 MB | project code | Default. No download, deterministic, lexical only. |
| `sentence-transformers/all-MiniLM-L6-v2` | sentence_transformers | 384 | ~90 MB | Apache-2.0 | Recommended semantic model for 16 GB CPU-only machines. |
| `BAAI/bge-small-en-v1.5` | sentence_transformers | 384 | ~130 MB | MIT | Stronger English retrieval per CPU second. |
| `nomic-embed-text` | ollama | 768 | ~270 MB | Apache-2.0 | Needs a 768-dimension column; not compatible with `vector(384)`. |

Decision for this repository: the default stays `hashing-lexical` so a fresh
checkout runs with no model download. The recommended semantic model is
`all-MiniLM-L6-v2` because it is 384-dimensional (it matches the existing vector
column), runs fast on CPU and needs about 90 MB.

Do not mix models in one index. `EMBEDDING_DIMENSIONS` must equal the model's
dimension; startup rejects a mismatch. To use `nomic-embed-text` you must change
the vector column to 768 and re-index.

## 5. Embedding records

```mermaid
erDiagram
    documents ||--o{ document_versions : has
    document_versions ||--o{ document_chunks : has
    document_chunks ||--o{ chunk_embeddings : "one active vector per model"
    organizations ||--o{ chunk_embeddings : owns
    workspaces ||--o{ chunk_embeddings : scopes
    embedding_indexes }o--|| workspaces : "one row per model"
    embedding_jobs }o--|| workspaces : runs_in

    chunk_embeddings {
        uuid id PK
        uuid chunk_id FK
        uuid document_id FK
        uuid document_version_id FK
        uuid organization_id FK
        uuid workspace_id FK
        string embedding_model
        string embedding_model_version
        int embedding_dimension
        vector embedding
        string content_checksum
        datetime created_at
        datetime updated_at
    }
```

Rules enforced in code and in the schema:

* `UNIQUE(chunk_id, embedding_model, embedding_model_version)` prevents a second
  vector for the same chunk and configuration, even with two workers.
* Foreign keys with `ON DELETE CASCADE` remove vectors when their chunk, version,
  document or tenant is deleted, so no orphan can survive.
* `content_checksum` is the SHA-256 of the normalized text. When it is unchanged,
  the existing vector is reused instead of recomputed.
* `embedding_indexes` stores index type, parameters, status, active count and the
  last error for one workspace and model configuration.
* `embedding_jobs` stores kind (`document` or `workspace`), state, attempts and
  statistics.

## 6. Versioning lifecycle

```mermaid
sequenceDiagram
    participant U as User
    participant D as Document service
    participant P as Ingestion pipeline
    participant I as Embedding indexer
    participant E as Provider
    participant DB as PostgreSQL

    U->>D: Upload version 2
    D->>P: Enqueue ingestion
    P->>P: Extract and chunk
    P->>I: record_version(chunks)
    I->>DB: Load existing vectors for this version
    I->>E: Embed only changed chunks
    E-->>I: Vectors
    I->>DB: Delete changed rows, insert new rows
    P->>DB: Set version 2 as current
    P->>I: purge_document_versions()
    I->>DB: Delete vectors of version 1
    P-->>U: Version 2 ready
```

* A new version becomes current only after chunks and vectors are written.
* Superseded versions keep their chunks (history) but lose their vectors, so no
  stale vector can rank in a search.
* Retrievers join `document_versions` and filter `is_current = true`, so history
  text is never returned.
* A failed extraction or embedding run rolls back the transaction; the previous
  current version and its vectors stay untouched.

## 7. pgvector setup

1. Install PostgreSQL 16 or newer and the pgvector extension
   (`postgresql-16-pgvector` on Debian/Ubuntu).
2. Create the database and a role, then set `DATABASE_URL`, for example:

   ```powershell
   $env:DATABASE_URL = "postgresql+asyncpg://nexus:nexus@localhost:5432/nexus"
   ```

3. Run the migrations:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```

   Migration `0004` runs `CREATE EXTENSION IF NOT EXISTS vector`, creates
   `chunk_embeddings.embedding` as `vector(384)` and adds the HNSW cosine index.

4. Verify:

   ```sql
   SELECT extname FROM pg_extension WHERE extname = 'vector';
   SELECT indexname FROM pg_indexes WHERE tablename = 'chunk_embeddings';
   ```

The SQLite path keeps the vector as a JSON array and scores in Python. It is a
development and test fallback, not a vector database.

## 8. Index strategy

| Type | When to use | Cost |
| --- | --- | --- |
| HNSW (default) | Normal use, incremental inserts, good recall | Memory grows with rows; build time grows |
| IVFFlat | Very large, rarely changing corpus with a controlled rebuild window | Recall depends on `lists` and probe count; must be rebuilt after growth |
| Flat (no ANN) | Small corpus or exact search in tests | Exact but slow above a few thousand rows |

The default HNSW parameters are `m = 16` and `ef_construction = 64`
(`EMBEDDING_INDEX_HNSW_M`, `EMBEDDING_INDEX_HNSW_EF_CONSTRUCTION`). At query
time, `SET hnsw.ef_search = 40` is a reasonable starting point; raise it when
recall matters more than latency.

Only one ANN index is created. Adding both HNSW and IVFFlat on the same column
doubles memory and index maintenance for no extra win.

Tenant filtering happens in the `WHERE` clause of the query, not after ranking.
pgvector applies the filter after the graph walk, so a very large multi-tenant
table can lose recall; in that case use a partial index per large tenant or
increase `ef_search`. This is a known pgvector trade-off.

## 9. Embedding jobs

| Kind | Purpose |
| --- | --- |
| `document` | Re-embed the current version of one document without re-parsing it. |
| `workspace` | Re-embed every active document and remove other model versions. |

Jobs use the Phase 3 runner (`inline` or `background` with bounded concurrency),
not a second queue. A job has `attempts`, `max_attempts`, `error_message` and
`stats` (`indexed`, `reused`, `batches`, `retries`, `duration_ms`, model).

Failure handling: a failed job marks the index `failed`, keeps every existing
vector, and can be retried until `max_attempts`. When the retry limit is reached,
queue a rebuild instead.

## 10. Tenant security

* `organization_id` and `workspace_id` are taken from the authenticated tenant
  context, never from a request body.
* The document is resolved with organization and workspace filters inside the
  SQL statement.
* The workspace index and job queries carry the same filters.
* Vector records duplicate the tenant columns and foreign keys, so a row cannot
  exist without an owning organization, workspace, document and version.
* Tests cover cross-tenant read, write and job access.

## 11. Observability

Metrics (Prometheus names, `nexus_` prefix):

* `embeddings_generated_total{provider,model}`,
* `embedding_failures_total{provider,model}`,
* `embedding_duration_seconds{provider,model}`,
* `embedding_batch_size{provider,model}`,
* `embedding_index_rebuilds_total{provider,model}`.

Endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/embeddings/health` | Provider health, model availability, dimension, index type |
| `GET` | `/api/v1/embeddings/index` | Workspace index status and counts |
| `POST` | `/api/v1/embeddings/index/rebuild` | Queue a full re-embed |
| `POST` | `/api/v1/embeddings/index/purge` | Delete vectors of superseded versions |
| `GET` | `/api/v1/embeddings/documents/{id}` | Embedding coverage of one document |
| `POST` | `/api/v1/embeddings/documents/{id}` | Queue an incremental re-index |
| `GET` | `/api/v1/embeddings/jobs` | Recent embedding jobs |
| `GET` | `/api/v1/embeddings/jobs/{id}` | One job |
| `POST` | `/api/v1/embeddings/jobs/{id}/retry` | Retry a failed job |

Logs record counts, model name and durations. Document text, vectors and secrets
are never logged.

## 12. Windows PowerShell setup

```powershell
cd C:\path\to\nexus-ai-enterprise-rag
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Optional: local semantic embeddings (about 90 MB, one time)
pip install sentence-transformers

$env:EMBEDDING_PROVIDER = "sentence_transformers"
$env:EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
$env:EMBEDDING_DIMENSIONS = "384"
python scripts\dev_api.py
```

Ollama alternative:

```powershell
ollama serve
ollama pull nomic-embed-text      # 768 dimensions; needs a 768 vector column
$env:EMBEDDING_PROVIDER = "ollama"
$env:EMBEDDING_MODEL = "nomic-embed-text"
```

After a model change, rebuild the index:

```powershell
Invoke-RestMethod -Method Post "$base/embeddings/index/rebuild" -Headers $headers
```

## 13. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ai_embedding_dimension_mismatch` at startup | Model dimension differs from the column | Use a 384-dimension model or migrate the column |
| `ai_model_not_found` with Ollama | Model not pulled | `ollama pull <model>` |
| `ai_provider_unavailable` | Ollama is not running or unreachable | `ollama serve`, check `EMBEDDING_BASE_URL` |
| Status `stale` with `embedded_chunks < chunk_count` | A version was never indexed or a job failed | Queue a rebuild |
| `sentence-transformers is not installed` | Optional extra missing | `pip install sentence-transformers` |
| HNSW index missing in PostgreSQL | Migration not applied | `alembic upgrade head` |
| Slow first request | Model is loading | Warm up with a small index run |

## 14. Verification status

Verified in this environment: SQLite path, the full test suite, the hashing
provider, batching, retries, validation, checksums, duplicate prevention,
version purge, job failure recovery, tenant isolation and the API surface.

Not verified here: PostgreSQL with pgvector and Ollama embeddings, because
neither service runs in this environment. Migration `0004` and the PostgreSQL
retriever SQL are written but have not been executed against a real PostgreSQL
server.
