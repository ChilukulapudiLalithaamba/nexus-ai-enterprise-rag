# Service communication

In v1 all calls are in-process function calls through typed interfaces. The
diagrams show where a network hop would appear after a future service split.

## Upload and ingestion

```mermaid
sequenceDiagram
    autonumber
    participant UI as Next.js
    participant GW as API gateway
    participant DOC as DocumentService
    participant ST as StorageBackend
    participant ING as IngestionService
    participant PL as IngestionPipeline
    participant EMB as EmbeddingProvider
    participant DB as PostgreSQL

    UI->>GW: POST /api/v1/documents (multipart)
    GW->>DOC: upload(tenant, file)
    DOC->>DOC: validate extension, size, magic bytes, sha256
    DOC->>DB: find document with same (workspace, sha256)
    alt duplicate
        DOC-->>GW: existing document, duplicate=true
    else new
        DOC->>ST: save bytes (atomic write)
        DOC->>DB: insert document + version
        DOC->>ING: enqueue(document, version)
        ING->>DB: insert ingestion_job (one per version)
        ING->>PL: run(job) [inline or background]
        PL->>ST: read bytes
        PL->>PL: extract → clean → chunk
        PL->>EMB: embed_documents(batch of 32)
        PL->>DB: replace chunks, mark indexed
        ING-->>DOC: job id
        DOC-->>GW: document(status=indexed), job id
    end
```

## Question answering

```mermaid
sequenceDiagram
    autonumber
    participant GW as API gateway
    participant GEN as GenerationService
    participant ORC as Orchestrator
    participant RET as RetrievalService
    participant LLM as LLMProvider
    participant DB as PostgreSQL

    GW->>GEN: ask(tenant, question, top_k, strategy)
    GEN->>DB: load conversation + last 6 messages
    GEN->>ORC: rewrite(question)
    ORC-->>GEN: cleaned query
    GEN->>RET: search(strategy=hybrid)
    RET->>DB: pgvector cosine + ts_rank_cd (or SQLite fallbacks)
    RET-->>GEN: ranked chunks
    GEN->>ORC: assemble context (token budget) + build prompt
    GEN->>LLM: complete(messages)
    LLM-->>GEN: answer text
    GEN->>ORC: citations + validation
    GEN->>DB: persist user and assistant messages
    GEN-->>GW: answer, citations, confidence, flags
```

## Ports and adapters

| Port (protocol) | v1 adapter | Future adapter |
| --- | --- | --- |
| `StorageBackend` | `LocalFileStorage` | S3 / MinIO |
| `Retriever` | pgvector + PostgreSQL FTS | Qdrant, OpenSearch |
| `EmbeddingProvider` | hashing (lexical), Ollama, sentence-transformers | hosted embeddings |
| `LLMProvider` | extractive baseline, Ollama, OpenAI-compatible | hosted models |
| `IngestionEnqueuer` | `IngestionService` | broker-backed worker |
| `AuditWriter` | SQL audit table | event stream |
| `JobRunner` | inline / asyncio task | Celery / RQ / arq |
| `Reranker` | none / lexical coverage | cross-encoder |
| `OrchestratorGraph` | sequential | LangGraph |

## Cross-context contracts

* Identity owns the tenant vocabulary. `TenantContext` (user, organization,
  workspace, role) is the only way other services learn who is calling.
* Documents and ingestion exchange identifiers (`document_id`,
  `document_version_id`) — never ORM objects across boundaries.
* Retrieval returns `RetrievedChunk`; generation converts it to an internal
  `SearchHit`. Neither imports the other's repositories.
* Audit is write-only for other services (`AuditWriter`).

## Failure behaviour

| Failure | Behaviour |
| --- | --- |
| Database unreachable | `/health/ready` returns 503; requests return 503 envelopes |
| Ollama unreachable | `502`-class provider error with a hint to start Ollama |
| Extraction fails | job `failed` with `error_message`, document status `failed` |
| LLM returns no citations | answer marked `grounded=false`, issue recorded |
| Audit insert fails | logged as an error; the user request still succeeds |
