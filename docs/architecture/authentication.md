# Authentication and authorization

```mermaid
sequenceDiagram
    autonumber
    participant UI as Client
    participant GW as Gateway
    participant ID as IdentityService
    participant DB as Database

    UI->>GW: POST /api/v1/auth/login {email, password}
    GW->>ID: login()
    ID->>DB: user by email (or dummy verify on miss)
    ID->>ID: argon2id verify, lockout check
    ID->>DB: membership + workspace
    ID->>DB: refresh token row (sha256 hash, jti, expiry)
    ID-->>UI: access token (15 min) + refresh token (7 days)
    UI->>GW: GET /api/v1/documents + Bearer access
    GW->>ID: resolve_tenant(token)
    ID->>DB: reload user, membership, workspace
    ID-->>GW: TenantContext(user, org, workspace, role)
    GW->>DB: scoped query
    GW-->>UI: data
```

## Tokens

| Property | Access token | Refresh token |
| --- | --- | --- |
| Lifetime | 15 min (`ACCESS_TOKEN_TTL_MINUTES`) | 7 days (`REFRESH_TOKEN_TTL_DAYS`) |
| Claims | `sub`, `org`, `ws`, `role`, `scp`, `jti`, `iat`, `exp`, `iss`, `aud`, `typ` | `sub`, `org`, `ws`, `role`, `jti` |
| Storage | Client memory | Client storage + SHA-256 hash in `refresh_tokens` |
| Rotation | — | Every refresh issues a new pair and revokes the old `jti` |

Hardening in the implementation:

* `typ` is checked, so a refresh token cannot be used as an access token.
* Algorithm is fixed server-side (`HS256`/`HS384`/`HS512` allowlist); `alg: none`
  and RS/HS confusion are rejected.
* `iss`, `aud`, `exp`, `iat`, `sub`, `jti` are required and validated.
* Refresh reuse revokes every token of that user and returns
  `refresh_token_reused`.
* Password change revokes all refresh tokens.
* Five failed logins lock the account for 15 minutes.
* Unknown email and wrong password return the same message and comparable timing
  (dummy Argon2 verification).

## Password storage

Argon2id (`argon2-cffi`): 32 MiB memory, 2 iterations, 2 lanes, 16-byte salt,
32-byte hash. Parameters are tuned for a CPU-only laptop and re-checked on login
(`needs_rehash`) so they can be raised later. Policy: 12–128 characters, upper,
lower, digit, not a common password, not the email local part.

## Roles and permissions

Permission checks live in `packages/security/nexus_security/permissions.py`.

| Permission | Super admin | Org admin | Workspace admin | Member | Viewer |
| --- | --- | --- | --- | --- | --- |
| `document:read` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `document:create` | ✓ | ✓ | ✓ | ✓ | ✗ |
| `document:delete` | ✓ | ✓ | ✓ | ✗ | ✗ |
| `document:ingest` | ✓ | ✓ | ✓ | ✗ | ✗ |
| `search:execute` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `chat:execute` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `org:manage_members` | ✓ | ✓ | ✗ | ✗ | ✗ |
| `audit:read` | ✓ | ✓ | ✓ | ✗ | ✗ |
| `evaluation:run` | ✓ | ✓ | ✓ | ✗ | ✗ |
| `system:admin` | ✓ | ✗ | ✗ | ✗ | ✗ |

## Tenant isolation

Three independent checks:

1. **Token → database**: `resolve_tenant` reloads user and membership; a deleted
   membership invalidates the session immediately.
2. **Tenant context**: services filter on `organization_id` (and
   `workspace_id`) from the context, never from the request body.
3. **Workspace header**: `X-Workspace-ID` must belong to the caller's
   organization; a workspace-scoped membership cannot switch workspaces.

Documents, conversations and evaluation runs belonging to another organization
return `404` (not `403`) so existence is not leaked.

## Known gaps

* Email verification and password reset are not implemented (no mail provider);
  registration sets `is_verified=false`.
* MFA, SSO/SAML and API keys are not implemented.
* Access tokens cannot be revoked before expiry (15 minutes); refresh tokens can.
* The rate limiter is per process, not distributed.
