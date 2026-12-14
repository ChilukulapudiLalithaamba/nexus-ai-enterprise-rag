# Hybrid search

## 1. Purpose

Combine semantic recall with exact matching.

## 2. User access

`search:execute`.

## 3. Where to find it

Default strategy in chat and the search page.

## 4. Frontend implementation

Search page and chat; results display scores and explanations.

## 5. Backend implementation

`retrieval_service/application/engine.py` and `hybrid.py`: run both retrievers, fuse with weighted RRF, diversify, expand parents.

## 6. Database implementation

`document_chunks`, `embedding_records`, `documents`, `retrieval_quality_events`.

## 7. API integration

`POST /retrieval/hybrid` or `/search` with `strategy: "hybrid"`; `GET /retrieval/strategies`.

## 8. Workflow

Query → dense and lexical candidates → RRF → filters → diversify → ranked results with timings.

## 9. Inputs and outputs

Output includes dense, lexical and fused scores, rank, explanation, candidate counts and warnings.

## 10. Dependencies

Embedding provider plus retrieval service.

## 11. How to use

Use the default strategy; ask a question in chat or run a search.

## 12. Error handling

`unknown_retrieval_strategy` `422`; partial failure returns warnings and available results.

## 13. Security

Both retrievers apply the same tenant filters.

## 14. Testing

`tests/integration/test_hybrid_retrieval.py`, `tests/unit/test_retrieval_engine.py`. Verified live.

## 15. Limitations

RRF weights are configuration, not tuned per tenant.

## Related

* [Reranking](reranking.md)
* [Retrieval workflow](../workflows/retrieval-workflow.md)
