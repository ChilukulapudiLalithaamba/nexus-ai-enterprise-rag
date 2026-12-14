# Authentication workflow

## Purpose

Explain how a session is created, refreshed and revoked.

## Actors and permissions

Any user. `/auth/login` and `/auth/refresh` are public.

## Preconditions

An active account exists and the API is reachable.

## Steps

1. The user submits email and password on `/login`.
2. The client sends `POST /api/v1/auth/login`.
3. On success it stores the token pair and calls `/auth/me`.
4. Later requests send `Authorization: Bearer <access_token>`.
5. On `401 token_expired` the client calls `/auth/refresh` once and retries.
6. Sign-out calls `/auth/logout` and clears local state.

## Internal flow

The identity service verifies the Argon2id hash, resets failed counters,
issues a JWT access token and a random refresh token stored as a hash. Refresh
rotates the token; reusing a rotated token revokes the family. Five failures lock
the account for `LOCKOUT_MINUTES`.

## Expected result

The user reaches the dashboard; after 15 minutes the session refreshes silently.

## Common errors

`401 invalid_credentials`, `401 token_expired`, `401 refresh_token_reused`, lockout message after `MAX_FAILED_LOGINS`.

## Related

* [Authentication feature](../features/authentication.md)
* [Authentication architecture](../architecture/authentication-architecture.md)
