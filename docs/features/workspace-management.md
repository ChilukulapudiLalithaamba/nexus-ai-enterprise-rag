# Workspace management

## 1. Purpose

Separate knowledge and conversations by team or topic.

## 2. User access

Read for all members; `workspace:create`, `workspace:update`, `workspace:delete` for admins.

## 3. Where to find it

**Organization** page workspace card and the header workspace selector.

## 4. Frontend implementation

Workspace list with inline rename and archive confirmation; `AuthProvider.selectWorkspace` stores the choice and rebuilds the API client.

## 5. Backend implementation

`app/api/v1/workspaces.py`; `identity_service` workspace methods.

## 6. Database implementation

`workspaces`, `memberships` (workspace-scoped roles).

## 7. API integration

`POST /workspaces`, `PATCH /workspaces/{id}`, `POST /workspaces/{id}/archive`, `DELETE /workspaces/{id}`, member routes.

## 8. Workflow

Choose workspace → `X-Workspace-ID` sent on calls → services filter by it. Archive hides it and makes it read-only.

## 9. Inputs and outputs

Create body `{"organization_id","name","description"}`. Rename body `{"name"}`.

## 10. Dependencies

Identity service, header-based tenant context.

## 11. How to use

1. Open **Organization**. 2. Use **Create workspace** or **Rename**. 3. Select the workspace in the header.

## 12. Error handling

`409` duplicate slug; `403` without permission; `404` outside the organization.

## 13. Security

A token bound to one workspace cannot read another workspace of the same organization.

## 14. Testing

`tests/integration/test_phase2_management.py`, `tests/integration/test_retrieval_security.py`. Rename and archive controls verified in the browser.

## 15. Limitations

No collection hierarchy inside a workspace.

## Related

* [Workspace workflow](../workflows/workspace-workflow.md)
* [Multi-tenancy](../architecture/multi-tenancy-architecture.md)
