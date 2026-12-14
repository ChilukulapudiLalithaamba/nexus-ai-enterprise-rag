# Embeddings

## 1. Purpose

Represent chunks numerically so meaning-based search works.

## 2. User access

`document:read` inspects index status; `document:ingest` rebuilds.

## 3. Where to find it

Index status via API and the dashboard readiness; no dedicated page.

## 4. Frontend implementation

Not exposed as its own screen; chat and search rely on it.

## 5. Backend implementation

`embedding_service` and `nexus_ai_core/embeddings` adapters (hashing default, Ollama, sentence-transformers).

## 6. Database implementation

`embedding_records` (chunk id, model, dimensions, vector), `embedding_jobs`.

## 7. API integration

`GET /embeddings/health`, `GET /embeddings/index`, `POST /embeddings/index/rebuild`, `POST /embeddings/index/purge`, `GET /embeddings/documents/{id}`, `POST /embeddings/jobs/{id}/retry`.

## 8. Workflow

Chunks → batch embed → validate dimensions → store vectors → index status.

## 9. Inputs and outputs

Output: counts by state, model name, dimension (384) and index type. Vectors are never returned.

## 10. Dependencies

Provider adapter; optional Ollama or sentence-transformers.

## 11. How to use

Use the API to inspect index health and rebuild when the model changes.

## 12. Error handling

`ProviderUnavailableError` makes the job fail with a retryable error; dimension mismatch is rejected.

## 13. Security

Embeddings are tenant-scoped; old version vectors are deleted when a new version becomes current.

## 14. Testing

`tests/unit/test_embedding_generation.py`, `tests/integration/test_embedding_index.py`.

## 15. Limitations

Default hashing embeddings are lexical, not neural. Neural providers were not executed.

## Related

* [Semantic search](semantic-search.md)
* [Embedding indexing deep dive](../architecture/embedding-indexing.md)
