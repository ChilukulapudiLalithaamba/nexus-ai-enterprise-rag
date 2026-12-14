# Roles and permissions

## 1. Purpose

Give each person the smallest set of actions they need.

## 2. User access

`super_admin`, `org_admin`, `workspace_admin`, `member`, `viewer`.

## 3. Where to find it

Effective permissions appear in **Settings**; roles are edited in **Team**.

## 4. Frontend implementation

`hasPermission()` from `AuthProvider` hides actions; badges show roles.

## 5. Backend implementation

`packages/security/nexus_security/permissions.py` and `TenantContext`.

## 6. Database implementation

`roles`, `permissions`, `role_permissions` catalogs; `memberships.role` holds the assignment.

## 7. API integration

Permissions arrive in `GET /auth/me` as `permissions: string[]`.

## 8. Workflow

Role → permission set → tenant context → `tenant.require(...)` in services.

## 9. Inputs and outputs

Example permission strings: `document:create`, `approval:decide`, `evaluation:run`.

## 10. Dependencies

Shared enums and security package.

## 11. How to use

1. Open **Team**. 2. Change a member's role. 3. The member's next request uses the new permission set.

## 12. Error handling

`403 permission_denied` with the required permission in `details`.

## 13. Security

Enforced on the server; the UI is a convenience, not the control.

## 14. Testing

`tests/unit/test_security_primitives.py`, RBAC cases in integration tests. Verbose: a viewer upload returned `403`.

## 15. Limitations

No custom roles or per-document ACLs.

## Related

* [Authentication architecture](../architecture/authentication-architecture.md)
* [Viewer workflow](../workflows/viewer-workflow.md)
