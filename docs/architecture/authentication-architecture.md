# Authentication architecture

## Credentials

* Passwords are hashed with Argon2id and verified in constant time. A dummy hash
  keeps failed-login timing similar for unknown accounts.
* Policy: 12–128 characters, upper case, lower case, digit, not containing the
  email name. Login attempts are counted and the account locks after
  `MAX_FAILED_LOGINS` for `LOCKOUT_MINUTES`.

## Tokens

```mermaid
sequenceDiagram
    participant UI
    participant API
    participant DB
    UI->>API: POST /auth/login
    API->>DB: verify password hash
    API-->>UI: access token (15 min) + refresh token (7 days)
    UI->>API: API call with Bearer access token
    API->>API: verify signature, audience, issuer, type
    UI->>API: POST /auth/refresh when 401
    API->>DB: rotate refresh token (old one marked used)
    API-->>UI: new access + refresh token
    UI->>API: reuse of a rotated token
    API->>DB: revoke the token family
    API-->>UI: 401 refresh_token_reused
```

* JWT claims include subject, organization, workspace, role, permissions, type,
  issuer, audience and expiry.
* Refresh tokens are stored hashed with a family id, used time and expiry.
  Reuse revokes the family.
* Change-password and logout-all revoke every refresh token of the user.

## Request identity

`get_tenant` reads the bearer token, validates it and resolves the workspace from
`X-Workspace-ID` (defaulting to the token's workspace). The resulting
`TenantContext` carries user, email, organization, workspace, role and effective
permissions; every service call requires it.

## Password reset

`POST /auth/forgot-password` issues a single-use, time-limited token. In
development the token is returned in the response because no mail provider is
configured; in production it would be delivered by email. `POST
/auth/reset-password` consumes it and revokes all sessions.

## Not implemented

MFA, SSO/SAML/OIDC, SCIM, email verification delivery and API keys.

## Related

* [Authentication deep dive](authentication.md)
* [Roles and permissions](../features/roles-and-permissions.md)
* [Refresh rotation ADR](../adr/0005-refresh-token-rotation.md)
