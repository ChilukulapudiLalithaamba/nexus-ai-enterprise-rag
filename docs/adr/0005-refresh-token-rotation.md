# ADR 0005 — Refresh-token rotation with reuse detection

Status: accepted (2026-12-10)

## Context

Long-lived JWTs cannot be revoked. Short access tokens need a refresh mechanism
that survives a database leak and can be revoked.

## Decision

* Access token: 15 minutes, stateless.
* Refresh token: JWT with a `jti`, stored as a SHA-256 hash in `refresh_tokens`
  with expiry, user agent and IP.
* Every refresh rotates: the old row is marked revoked with
  `replaced_by_jti`.
* Presenting a revoked token is treated as theft: every token of that user is
  revoked and the request fails with `refresh_token_reused`.
* Password change revokes all tokens.

## Consequences

* A stolen refresh token is usable once and then burns the whole family, which
  forces a re-login.
* Extra write per refresh; one indexed lookup per refresh.
* Access tokens remain valid up to 15 minutes after logout. Acceptable for v1;
  a denylist or shorter TTL is the next step.
