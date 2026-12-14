# User management

## 1. Purpose

Keep the organization directory and roles correct.

## 2. User access

`org:manage_members` (organization admin). Others see a read-only list.

## 3. Where to find it

**Team** page (`/team`).

## 4. Frontend implementation

`app/(app)/team/page.tsx`: member table, role selector, remove confirmation, invitation form.

## 5. Backend implementation

`app/api/v1/team.py`, `organizations.py`; `identity_service` member methods.

## 6. Database implementation

`memberships` (role, is_active, organization_id, workspace_id), `users`.

## 7. API integration

`GET/POST /team/members`; `PATCH /organizations/{org}/members/{user_id}`; `DELETE` the same path.

## 8. Workflow

List members → change role or remove → membership updated and audited; removal revokes the user's refresh tokens.

## 9. Inputs and outputs

Role update body `{"role":"member"}`. Removal returns `204`.

## 10. Dependencies

Identity service, `org:manage_members` permission.

## 11. How to use

1. Open **Team**. 2. Change a role in the row selector. 3. To remove, select **Remove** and confirm.

## 12. Error handling

`403` without permission; `400` when a role would exceed the caller's rank; `404` for a user outside the organization.

## 13. Security

Only organization-level members can manage members. Self-removal is hidden in the UI; the API also refuses to grant a higher role than the caller has.

## 14. Testing

`tests/integration/test_phase2_management.py`. Role editing was not clicked in the browser because the demo tenant has one member; API wiring is typechecked and covered by backend tests.

## 15. Limitations

No bulk operations and no member deactivation toggle in the UI.

## Related

* [Roles and permissions](roles-and-permissions.md)
* [Invitations](invitations.md)
