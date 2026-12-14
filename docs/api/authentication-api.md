# Authentication API

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| POST | `/auth/register` | none | User + organization + workspace |
| POST | `/auth/login` | none | `TokenPair` |
| POST | `/auth/refresh` | none | Rotates the refresh token |
| POST | `/auth/logout` | token | Revokes one or all tokens |
| GET | `/auth/me` | token | Profile, role, permissions |
| POST | `/auth/change-password` | token | Revokes all sessions |
| POST | `/auth/logout-all` | token | Revokes all sessions |
| POST | `/auth/forgot-password` | none | Dev returns a reset token |
| POST | `/auth/reset-password` | none | Consumes the token |

## Example

```http
POST /api/v1/auth/login
Content-Type: application/json

{"email":"user@example.com","password":"<password>"}
```

```json
{"success": true, "data": {"access_token": "...", "refresh_token": "...", "token_type": "bearer", "expires_in": 900}}
```

## Errors

`401 authentication_failed`, `401 token_expired`, `401 refresh_token_reused`,
`409 email_taken`, `422 validation_error`.

## Related

* [Authentication feature](../features/authentication.md)
