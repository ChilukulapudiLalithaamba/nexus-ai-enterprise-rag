# Lexical search

## 1. Purpose

Find exact names, codes and phrases that embeddings can miss.

## 2. User access

`search:execute`.

## 3. Where to find it

**Search** page results; used inside hybrid chat retrieval.

## 4. Frontend implementation

Search page; the strategy selector uses the hybrid default.

## 5. Backend implementation

BM25 in `retrieval_service/application/bm25.py`; PostgreSQL full-text adapter for the production path.

## 6. Database implementation

`document_chunks`, `documents`.

## 7. API integration

`POST /retrieval/lexical` or `POST /search` with `strategy: "lexical_only"`.

## 8. Workflow

Query → tokenize and score with BM25 → filter → rank.

## 9. Inputs and outputs

Body `{"query":"error code 4031","top_k":5}`; results carry lexical scores.

## 10. Dependencies

Retrieval service.

## 11. How to use

Select **Search**, enter exact words, submit.

## 12. Error handling

Empty query `422`.

## 13. Security

Tenant and workspace filters always apply.

## 14. Testing

`tests/unit/test_retrieval_engine.py`, `tests/integration/test_hybrid_retrieval.py`.

## 15. Limitations

The Python BM25 implementation is used on SQLite; PostgreSQL FTS was not run.

## Related

* [Hybrid search](hybrid-search.md)
* [Retrieval architecture](../architecture/hybrid-retrieval.md)
