# Reranking

## 1. Purpose

Improve ordering when the hardware allows a stronger model.

## 2. User access

`search:execute`; controlled by administrators through settings.

## 3. Where to find it

Not shown as a separate screen; enabled with `RERANK_ENABLED` or `RERANKER_MODE`.

## 4. Frontend implementation

Result scores reflect the reranker when it is on.

## 5. Backend implementation

`retrieval_service/application/reranking.py` with lexical and cross-encoder modes.

## 6. Database implementation

No dedicated table; scores are returned per request.

## 7. API integration

`POST /search` with `"rerank": true`; `GET /retrieval/health` reports availability.

## 8. Workflow

Candidates → reranker → new order → response with rerank scores or a warning.

## 9. Inputs and outputs

Output adds `reranker_score` and `reranked`.

## 10. Dependencies

Optional `sentence-transformers` for cross-encoder mode.

## 11. How to use

Set `RERANKER_MODE=lexical` for a free local reranker, or install the model for cross-encoder.

## 12. Error handling

Missing model produces the `reranker_unavailable` warning; results remain valid.

## 13. Security

Reranking only reorders the caller's own candidates.

## 14. Testing

`tests/unit/test_retrieval_engine.py` covers the unavailable-reranker path.

## 15. Limitations

Cross-encoder reranking was not executed; no model was downloaded.

## Related

* [Hybrid search](hybrid-search.md)
* [Optional AI dependencies](../adr/0006-optional-ai-dependencies.md)
