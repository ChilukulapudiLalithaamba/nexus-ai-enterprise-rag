# Agent API

| Method | Path | Permission |
| --- | --- | --- |
| POST | `/agents/research` | `agent:run` |
| GET | `/agents/executions` | `agent:read` |
| GET | `/agents/executions/{id}` | `agent:read` |
| POST | `/agents/executions/{id}/cancel` | `agent:run` |
| GET | `/agents/executions/{id}/trace` | `agent:read` |
| GET | `/agents/approval-policy` | `agent:read` |
| PUT | `/agents/approval-policy` | `workspace:update` |

## Example

```http
POST /api/v1/agents/research
Authorization: Bearer <token>
X-Workspace-ID: <uuid>

{"question":"Compare the two retention policies","top_k":6,"max_subtasks":4}
```

## Response fields

`id`, `status`, `plan`, `result`, `risk_level`, `approval_id`, `step_count`,
`model_calls`, `retrieval_calls`, timestamps.

## States

`pending`, `running`, `awaiting_approval`, `completed`, `needs_revision`,
`rejected`, `failed`, `cancelled`, `expired`.

## Errors

`409 workspace_required`, `404 not_found`, `422 validation_error`.

## Related

* [Agent orchestration](../features/agent-orchestration.md)
