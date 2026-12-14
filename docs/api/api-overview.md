# API overview

## Base and docs

* Base URL: `http://127.0.0.1:8000/api/v1`
* Swagger UI: `http://127.0.0.1:8000/docs`
* ReDoc: `http://127.0.0.1:8000/redoc`
* OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
* Through the dashboard origin: `http://localhost:3000/docs`

## Response envelopes

```json
{"success": true, "data": {...}, "meta": {"request_id": "..."}}
{"success": false, "error": {"code": "permission_denied", "message": "...", "details": {}}, "meta": {"request_id": "..."}}
```

Health probes (`/health`, `/health/live`, `/health/ready`) answer without the
envelope.

## Headers

| Header | Purpose |
| --- | --- |
| `Authorization: Bearer <token>` | Identity |
| `X-Workspace-ID` | Workspace scope |
| `X-Request-ID` | Client correlation id, echoed back |
| `X-Correlation-ID` | Join related requests |

## Status codes

`200`, `201`, `202`, `204`, `400`, `401`, `403`, `404`, `409`, `413`, `415`,
`422`, `429`, `500`, `503`.

## Pagination

`?page=1&size=20`; responses include `items`, `page`, `size`, `total`, `pages`.

## Areas

| Area | Document |
| --- | --- |
| Authentication | [authentication-api.md](authentication-api.md) |
| Organizations | [organization-api.md](organization-api.md) |
| Workspaces | [workspace-api.md](workspace-api.md) |
| Documents | [document-api.md](document-api.md) |
| Retrieval | [retrieval-api.md](retrieval-api.md) |
| Chat | [chat-api.md](chat-api.md) |
| Agents | [agent-api.md](agent-api.md) |
| Approvals | [approval-api.md](approval-api.md) |
| Evaluation | [evaluation-api.md](evaluation-api.md) |
| Observability | [observability-api.md](observability-api.md) |
| Administration | [administration-api.md](administration-api.md) |
| Health | `/health`, `/health/live`, `/health/ready`, `/metrics` |

## Related

* [Full API reference](README.md)
* [API integration guide](../guides/api-integration.md)
