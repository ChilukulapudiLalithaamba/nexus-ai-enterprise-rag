# Registration and login

## 1. Purpose

Let a new team start with one action: account, organization and default workspace.

## 2. User access

Public. The new user becomes `org_admin` of the new organization.

## 3. Where to find it

`/register`, linked from the login page as **Create an organization**.

## 4. Frontend implementation

`app/(auth)/register/page.tsx` collects email, password, full name, organization and workspace name, validates locally and submits once.

## 5. Backend implementation

`POST /auth/register` calls `identity.register`, which creates user, organization, membership and workspace in one transaction.

## 6. Database implementation

`users`, `organizations`, `workspaces`, `memberships`.

## 7. API integration

`POST /api/v1/auth/register` → `RegisterResponse` (user, organization, workspace, tokens).

## 8. Workflow

Validate payload → normalize email → hash password → create rows → issue tokens → return the session.

## 9. Inputs and outputs

Input includes `email`, `password` (12+), `full_name`, `organization_name`, `workspace_name`. Output includes tokens and the new ids.

## 10. Dependencies

Email validation (`email-validator`), password policy, identity service.

## 11. How to use

1. Select **Create an organization**. 2. Fill all fields. 3. Select **Create account**. 4. You land in the dashboard as organization admin.

## 12. Error handling

`409 email_taken`; `422 validation_error` for a weak password or bad email.

## 13. Security

A new organization is isolated from existing tenants. The first user receives administrative permissions.

## 14. Testing

`tests/integration/test_auth_api.py`, `test_auth_phase2.py`. Verified live: a new tenant was created and scoped correctly.

## 15. Limitations

No email verification, captcha or invitation-only signup.

## Related

* [First-time setup](../workflows/first-time-setup.md)
* [Roles and permissions](roles-and-permissions.md)
