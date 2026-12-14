# Evaluation API

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/evaluation/datasets` | any member |
| GET | `/evaluation/datasets/{name}` | any member |
| POST | `/evaluation/runs` | `evaluation:run` |
| GET | `/evaluation/runs` | `evaluation:read` |
| GET | `/evaluation/runs/{id}` | `evaluation:read` |
| POST | `/evaluation/compare` | `evaluation:run` |
| GET | `/evaluation/metrics` | `evaluation:read` |
| POST | `/evaluation/agent-runs/{execution_id}` | `evaluation:run` |

## Example

```http
POST /api/v1/evaluation/runs
Authorization: Bearer <token>
X-Workspace-ID: <uuid>

{"dataset_name":"nexus_demo","top_k":5,"strategy":"hybrid"}
```

## Response

`run` (status, metrics, case count), `metrics[]`, `per_case[]`, `summary`.

## Metrics

Recall@K, Precision@K, MRR, nDCG@K, Hit Rate@K, MAP@K, latency and candidate
counts. Answer-quality metrics are lexical heuristics.

## Errors

`404` unknown dataset, `409 workspace_required`, `422` invalid parameters.

## Related

* [Evaluation framework](../features/evaluation-framework.md)
