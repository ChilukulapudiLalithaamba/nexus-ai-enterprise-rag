# Organization API

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/organizations` | member |
| POST | `/organizations` | member |
| GET | `/organizations/{id}` | member of org |
| PATCH | `/organizations/{id}` | `org:update` |
| DELETE | `/organizations/{id}` | `org:update` |
| GET | `/organizations/{id}/members` | `org:read` |
| PATCH | `/organizations/{id}/members/{user_id}` | `org:manage_members` |
| DELETE | `/organizations/{id}/members/{user_id}` | `org:manage_members` |
| GET | `/team/members` | `org:read` |
| POST | `/team/members` | `org:manage_members` |

## Example

```http
PATCH /api/v1/organizations/<org_id>/members/<user_id>
Authorization: Bearer <token>
Content-Type: application/json

{"role": "member"}
```

Response: `{"success": true, "data": {"updated": true}}`.

## Errors

`403 permission_denied`, `404 not_found`, `409 conflict` when a role exceeds the
caller's rank.

## Related

* [Organization management](../features/organization-management.md)
