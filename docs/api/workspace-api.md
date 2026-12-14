# Workspace API

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/workspaces` | member |
| POST | `/workspaces` | `workspace:create` |
| GET | `/workspaces/{id}` | member of org |
| PATCH | `/workspaces/{id}` | `workspace:update` |
| POST | `/workspaces/{id}/archive` | `workspace:delete` |
| DELETE | `/workspaces/{id}` | `workspace:delete` |
| POST | `/workspaces/{id}/members` | `org:manage_members` |
| PATCH/DELETE | `/workspaces/{id}/members/{user_id}` | `org:manage_members` |

## Example

```http
POST /api/v1/workspaces
Authorization: Bearer <token>
Content-Type: application/json

{"organization_id": "<uuid>", "name": "Policies", "description": "HR policies"}
```

## Errors

`403`, `404`, `409` duplicate slug, `422` invalid name.

## Related

* [Workspace management](../features/workspace-management.md)
