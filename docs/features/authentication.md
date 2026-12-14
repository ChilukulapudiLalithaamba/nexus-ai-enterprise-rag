# Authentication

## 1. Purpose

Prove who the caller is and keep a short-lived, revocable session.

## 2. User access

All users. Login and refresh are public; other endpoints need a valid access token.

## 3. Where to find it

Login page `/login`. Session controls in **Settings**.

## 4. Frontend implementation

`app/(auth)/login/page.tsx`, `components/providers/auth-provider.tsx`, `lib/api/session.ts`. The client retries once after refreshing when a call returns 401.

## 5. Backend implementation

`app/api/v1/auth.py` plus `identity_service/application/service.py` (login, refresh, logout, lockout).

## 6. Database implementation

`users` (email, password_hash, is_active, failed attempts, lockout), `refresh_tokens` (hashed token, family, used, expires).

## 7. API integration

`POST /api/v1/auth/login` → `TokenPair`. `POST /auth/refresh` rotates. `POST /auth/logout` revokes. `GET /auth/me` returns profile and permissions.

## 8. Workflow

Credentials → Argon2id verification → access token (15 min) + refresh token (7 days) → browser stores both → API calls send the access token.

## 9. Inputs and outputs

Input `{"email":"user@example.com","password":"…"}`. Output `{"access_token","refresh_token","token_type","expires_in"}`.

## 10. Dependencies

PyJWT, argon2-cffi, `SECRET_KEY`, token TTL settings.

## 11. How to use

1. Open `/login`. 2. Enter email and password. 3. Select **Sign in**. 4. The dashboard opens.

## 12. Error handling

`401 invalid_credentials`; `423`-style lockout message after `MAX_FAILED_LOGINS`; `401 token_expired` triggers the client refresh; `401 refresh_token_reused` clears the session.

## 13. Security

Passwords never leave the server. Tokens are signed JWTs with issuer, audience and type. Refresh reuse revokes the family.

## 14. Testing

`tests/integration/test_auth_api.py`, `test_auth_phase2.py`, `tests/unit/test_security_primitives.py`. Verified live: login, refresh via client, logout.

## 15. Limitations

No MFA or SSO. Access tokens are not individually revocable before expiry.

## Related

* [Authentication architecture](../architecture/authentication-architecture.md)
* [Authentication workflow](../workflows/authentication-workflow.md)
