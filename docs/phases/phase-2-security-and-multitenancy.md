# Phase 2 — Security and multi-tenancy

## Objective

Make identity, roles and tenant isolation real, so several organizations can use
one deployment without seeing each other's data.

## Problem being solved

A document assistant is only useful at work if it knows who is asking and which
workspace the answer may use. Phase 1 had a schema; Phase 2 made it enforced.

## Features implemented

* Registration with organization and default workspace creation.
* Argon2id password hashing and password policy.
* Access tokens and rotating refresh tokens with reuse detection.
* Account lockout after repeated failures.
* Roles and permissions with an enforced RBAC catalog.
* Organizations, workspaces, memberships, invitations.
* Password reset tokens.
* Team, organization and workspace management APIs.
* Cross-tenant denial tests.

## Architecture and components

`identity_service` owns users, organizations, workspaces, memberships, tokens
and invitations. `nexus_security` maps roles to permissions and defines
`TenantContext`. The gateway's `get_tenant` dependency builds that context from
the token and `X-Workspace-ID`.

## Backend implementation

`services/identity-service/identity_service/application/service.py` implements
registration, login, refresh, logout, member management, invitations and reset.
Repositories in `infrastructure/repositories.py` do the SQL. Audit writes happen
in the same transaction as the change.

## Frontend implementation

Login, register, forgot/reset password, invitation acceptance, team, organization
and settings pages. Role-specific actions are hidden when the profile lacks the
permission, and the server enforces the same rule.

## Database models and migrations

`0002_rbac_and_invitations.py` adds the role and permission catalog plus
invitations. `0003_password_reset_tokens.py` adds reset tokens. Models live in
`identity_service/infrastructure/models.py`.

## APIs involved

`/auth/*`, `/team/members`, `/organizations/*`, `/workspaces/*`,
`/invitations/*`.

## Security and permissions

Permissions are checked in services. Cross-tenant reads return `404`. Refresh
token reuse revokes the token family. Password change revokes all sessions.

## Dependencies

PyJWT, argon2-cffi, email-validator.

## User-facing functionality

Sign-up, sign-in, member management, invitations, role editing, workspace
management and password reset.

## Input and output

Input: credentials, member details, role changes. Output: `TokenPair`,
`MeResponse` with effective permissions, member and workspace records.

## How the feature connects to later phases

Every later request depends on `TenantContext` and its permission checks.

## How to run or test it

`python -m pytest tests/integration/test_auth_phase2.py tests/integration/test_phase2_management.py tests/security -q`

## Verification status

Verified: authentication, RBAC, cross-tenant denial and viewer restrictions pass
in the suite and in the live API checks (401/403/404 as expected).

## Known limitations

No MFA, SSO or SCIM. Email delivery for invitations and reset is not configured;
development returns tokens instead.

## Related

* [Authentication architecture](../architecture/authentication-architecture.md)
* [Roles and permissions](../features/roles-and-permissions.md)
* [Phase 3](phase-3-document-intelligence.md)
