# Retrieval API

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/search` | `search:execute` |
| POST | `/retrieval/search` | `search:execute` |
| POST | `/retrieval/semantic` | `search:execute` |
| POST | `/retrieval/lexical` | `search:execute` |
| POST | `/retrieval/hybrid` | `search:execute` |
| GET | `/retrieval/strategies` | any member |
| GET | `/retrieval/health` | any member |
| POST | `/retrieval/feedback` | `search:execute` |
| GET | `/retrieval/quality` | `evaluation:read` |
| GET | `/retrieval/feedback/export` | `evaluation:read` |
| GET | `/embeddings/health` | any member |
| GET | `/embeddings/index` | `document:read` |
| POST | `/embeddings/index/rebuild` | `document:ingest` |
| POST | `/embeddings/index/purge` | `document:ingest` |

## Example

```http
POST /api/v1/retrieval/hybrid
Authorization: Bearer <token>
X-Workspace-ID: <uuid>

{"query":"retention period","top_k":5,"rerank":false,"filters":{"mime_types":["text/plain"]}}
```

## Response

Ranked results with `dense_score`, `lexical_score`, `fused_score`, `rank`,
`explanation`, plus `timings`, `candidate_counts` and `warnings`.

## Errors

`422` empty or unknown strategy, `409 workspace_required`, `503` provider down.

## Related

* [Hybrid search](../features/hybrid-search.md)
* [Full retrieval reference](README.md)
