# Administration API

Administrative actions are normal v1 routes with specific permissions.

| Action | Endpoint | Permission |
| --- | --- | --- |
| Add a member | `POST /team/members` | `org:manage_members` |
| Change a role | `PATCH /organizations/{org}/members/{user}` | `org:manage_members` |
| Remove a member | `DELETE /organizations/{org}/members/{user}` | `org:manage_members` |
| Create an invitation | `POST /invitations` | `org:manage_members` |
| Revoke an invitation | `POST /invitations/{id}/revoke` | `org:manage_members` |
| Create a workspace | `POST /workspaces` | `workspace:create` |
| Archive a workspace | `POST /workspaces/{id}/archive` | `workspace:delete` |
| Set the approval policy | `PUT /agents/approval-policy` | `workspace:update` |
| Read the audit trail | `GET /audit/events` | `audit:read` |
| Clean telemetry | `POST /observability/cleanup` | admin |

## Related

* [Administrator workflow](../workflows/administrator-workflow.md)
* [Security guidelines](../operations/security-guidelines.md)
