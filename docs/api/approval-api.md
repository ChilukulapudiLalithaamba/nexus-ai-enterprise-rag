# Approval API

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/approvals?status=pending` | `agent:read` |
| GET | `/approvals/{id}` | `agent:read` |
| POST | `/approvals/{id}/approve` | `approval:decide` |
| POST | `/approvals/{id}/reject` | `approval:decide` |
| POST | `/approvals/{id}/revise` | `approval:decide` |

## Example

```http
POST /api/v1/approvals/<approval_id>/approve
Authorization: Bearer <token>
X-Workspace-ID: <uuid>

{"note":"Evidence checked"}
```

Response: the updated `AgentExecution`.

## Errors

`409 approval_decided`, `409 approval_expired`, `403 permission_denied`,
`404 not_found`.

## States

`pending`, `approved`, `rejected`, `revision_requested`, `expired`, `cancelled`.

## Related

* [Human approval](../features/human-approval.md)
* [Approval workflow](../workflows/approval-workflow.md)
