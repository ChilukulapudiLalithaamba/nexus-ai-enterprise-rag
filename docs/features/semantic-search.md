# Semantic search

## 1. Purpose

Find passages that match the intent even without the same words.

## 2. User access

`search:execute` (`member`, `workspace_admin`, `org_admin`, `super_admin`).

## 3. Where to find it

**Search** page and the chat retrieval path.

## 4. Frontend implementation

`app/(app)/search/page.tsx` with result list and scores.

## 5. Backend implementation

`retrieval_service` dense retriever; pgvector in PostgreSQL, cosine in Python for SQLite.

## 6. Database implementation

`embedding_records`, `document_chunks`, `documents`.

## 7. API integration

`POST /retrieval/semantic` or `POST /search` with strategy aliases.

## 8. Workflow

Query → embed → similarity search → filters → ranked results with scores.

## 9. Inputs and outputs

Body `{"query":"...","top_k":5}`. Output results with chunk ids and scores.

## 10. Dependencies

Embedding provider, retrieval service.

## 11. How to use

1. Open **Search**. 2. Enter a query. 3. Select **Search**.

## 12. Error handling

Empty query `422`; unavailable provider `503`.

## 13. Security

Tenant and workspace filters are always applied.

## 14. Testing

`tests/integration/test_hybrid_retrieval.py`, `test_retrieval_security.py`.

## 15. Limitations

SQLite cosine is linear. Quality depends on the embedding provider.

## Related

* [Hybrid search](hybrid-search.md)
* [Retrieval workflow](../workflows/retrieval-workflow.md)
