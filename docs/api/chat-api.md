# Chat API

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/chat/query` | `chat:execute` |
| POST | `/chat/stream` | `chat:execute` |
| POST | `/chat/verify` | `chat:read` |
| GET | `/chat/model` | none |
| GET | `/chat/conversations` | `chat:read` |
| POST | `/chat/conversations` | `chat:execute` |
| GET | `/chat/conversations/{id}` | `chat:read` |
| PATCH | `/chat/conversations/{id}` | `chat:execute` |
| DELETE | `/chat/conversations/{id}` | `chat:execute` |
| POST | `/chat/messages/{id}/feedback` | `chat:execute` |

## Example

```http
POST /api/v1/chat/query
Authorization: Bearer <token>
X-Workspace-ID: <uuid>
Content-Type: application/json

{"question":"How long are tickets retained?","top_k":6,"strategy":"hybrid","use_history":true}
```

## Response fields

`answer`, `grounded`, `insufficient_context`, `citations[]`, `confidence`,
`model`, `provider`, `latency_ms`, `usage`, `context_chunks`.

## Streaming events

`retrieval`, `token`, `done`, `error` over `text/event-stream`.

## Errors

`409 workspace_required`, `503 ai_provider_unavailable`, `422 validation_error`.

## Related

* [RAG question answering](../features/rag-question-answering.md)
