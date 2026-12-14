# Observability API

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/observability/health` | none |
| GET | `/observability/metrics` | `agent:read` |
| GET | `/observability/metrics/timeseries` | `agent:read` |
| GET | `/observability/traces` | `agent:read` |
| GET | `/observability/traces/{trace_id}` | `agent:read` |
| GET | `/observability/errors` | `agent:read` |
| GET | `/observability/alerts` | `agent:read` |
| GET | `/observability/summary` | `agent:read` |
| POST | `/observability/cleanup` | admin |

## Query parameters

`traces`: `page`, `size`, `service`, `operation`, `status`, `trace_id`,
`request_id`, `correlation_id`, `error_category`.

`errors`: `page`, `size`, `category`.

`alerts`: `page`, `size`, `severity`, `status`.

## Example

```http
GET /api/v1/observability/traces?page=1&size=20
Authorization: Bearer <token>
X-Workspace-ID: <uuid>
```

## Errors

`403 permission_denied`, `409 workspace_required`.

## Related

* [Observability](../features/observability.md)
