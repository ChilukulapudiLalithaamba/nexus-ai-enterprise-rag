# Security design

This document describes what the foundation protects, how, and what it does not
protect. It matches the code; if they disagree, the code is the source of truth
and this file is a bug.

## Assets

1. Document contents and derived chunks (tenant data).
2. Answers and citations (derived tenant data).
3. Credentials: password hashes, access tokens, refresh tokens.
4. Audit history (who did what, when).
5. Provider credentials (optional Ollama / OpenAI-compatible keys).

## Actors and trust boundaries

* Anonymous caller: can register, log in, refresh, read `/health`.
* Authenticated member: acts inside one organization (and usually one workspace).
* Organization admin: manages members, documents, evaluation and audit inside the
  organization.
* Platform super admin: every permission, still scoped to the token's organization.
* Operators: control the process, environment and database.

The API gateway is the only trusted boundary. Body fields are never trusted for
tenant identity: the organization and workspace come from the validated token.

## Authentication

* Passwords are hashed with **Argon2id** (`argon2-cffi` defaults). Plaintext is
  never stored or logged.
* Password policy: 12–128 characters, upper, lower, digit; must not contain the
  email local part; must differ from the current password on change.
* Login failures are counted per user; after `MAX_FAILED_LOGINS` the account is
  locked for `LOCKOUT_MINUTES`.
* Unknown emails are verified against a dummy hash so timing does not reveal
  whether an account exists.
* Access tokens: JWT HS256, 15-minute lifetime, claims `sub`, `typ`, `jti`,
  `iat`, `exp`, `iss`, `aud`, `org`, `ws`, `role`, `scp`. Only HS256/384/512 are
  accepted, so algorithm confusion (`none`, RS/HS mix-ups) is rejected.
* Refresh tokens: 7-day lifetime, single use. Each refresh rotates the token. A
  second use of a rotated token revokes **all** sessions for that user.
* Refresh tokens are stored as SHA-256 hashes; the database never holds the
  token itself.
* Changing or resetting a password revokes every refresh token.

## Authorization and tenant isolation

* Roles: `super_admin`, `org_admin`, `workspace_admin`, `member`, `viewer`.
  Permissions are a static matrix in `nexus_security.permissions`.
* A `TenantContext` is built per request from the **database**, not only from the
  token: the user, membership and role are reloaded, so a revoked membership takes
  effect immediately and a stale role claim cannot escalate access.
* Every queries filters on `organization_id`, and usually `workspace_id`. Listing,
  retrieval and chat all filter before ranking, never after.
* A token bound to workspace A cannot read workspace B (`assert_workspace_access`).
  A workspace must belong to the caller's organization (`resolve_tenant`).
* Only a super admin can grant the super admin role; `org_admin` cannot escalate.
* Viewers can read documents and ask questions but cannot create or delete
  documents.

## Upload safety

* Extension allowlist plus content-signature checks (PDF header, DOCX zip with
  `word/document.xml`, text detection for text formats).
* Size limits at three layers: reverse proxy, request middleware (64 MiB), and the
  upload validator (25 MiB default).
* File names are reduced to a base name and validated; storage keys are validated
  segment by segment and resolved paths must stay inside the storage root
  (`Path.is_relative_to`), which blocks traversal.
* Writes are atomic (temp file + `os.replace`), so a crash cannot leave a partial
  file behind.
* Duplicates are detected by SHA-256 per workspace.

## Prompt injection

Document text is untrusted. The orchestrator:

* delimits context blocks and labels them as data, not instructions;
* caps instruction priority with a system prompt that forbids following document
  instructions;
* validates that every citation quote exists verbatim in a retrieved chunk and
  rejects answers whose citations cannot be verified;
* refuses to answer ("insufficient context") instead of guessing.

These reduce risk; they do not remove it. A generative model can still be
manipulated. Treat answers as untrusted text.

## Secrets and logging

* Configuration is read once at startup and validated. Production refuses to start
  with the development `SECRET_KEY`.
* `safe_dict()` / `safe_snapshot()` expose only non-secret settings through
  `/health` and `/health/components`.
* Structured logging redacts fields whose names look like secrets (`password`,
  `token`, `secret`, `authorization`, `api_key`). Request bodies are not logged.
* Errors return a request ID and a generic message; stack traces stay in logs.

## Audit trail

Security-relevant actions (login success/failure, lockout, refresh reuse, member
changes, document upload/delete, chat, evaluation, password change) append to
`audit_events` in the caller's transaction. The table is append-only at the
application layer and scoped by organization for reads.

## Transport and headers

* CORS is an allowlist; `*` disables credentialed requests.
* Security headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy`.
* Trusted-host middleware is enabled when `TRUSTED_HOSTS` is not `*`.

## Known gaps (not production-ready)

* TLS termination is expected at a reverse proxy; the app serves plain HTTP.
* No MFA, SSO/SAML, password reset by email, or email verification flow.
* No encryption at rest for files or database rows beyond what the platform
  provides.
* Rate limiting is per process and in memory.
* No secret rotation tooling; changing `SECRET_KEY` invalidates all sessions.
* No CSRF token, because the API uses bearer tokens and no cookies.
* Dependency scanning blocks known CVEs in runtime requirements, but the
  development toolchain (vitest/vite) still reports advisories that need a major
  version update.
* No penetration test has been performed on this codebase.
