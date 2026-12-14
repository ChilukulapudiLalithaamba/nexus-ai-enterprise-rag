# Invitations

## 1. Purpose

Add a member without creating a password for them.

## 2. User access

`org:manage_members` creates and revokes; the invitee accepts.

## 3. Where to find it

**Team** page, **Invite by email** card and **Invitations** list; acceptance page `/accept-invitation`.

## 4. Frontend implementation

Team page form, pending list and revoke button; `app/(auth)/accept-invitation/page.tsx`.

## 5. Backend implementation

`app/api/v1/invitations.py`; `identity_service` invitation methods.

## 6. Database implementation

`invitations` (email, role, token hash, status, expires_at).

## 7. API integration

`POST /invitations`, `GET /invitations`, `POST /invitations/{id}/revoke`, `POST /invitations/accept`.

## 8. Workflow

Create → token returned in development (no mail provider) → invitee opens the page → accept → membership created/promoted.

## 9. Inputs and outputs

Create body `{"email","role","expires_in_days"}`. Accept body `{"token","full_name","password"}`.

## 10. Dependencies

Identity service; email delivery is not configured.

## 11. How to use

1. Open **Team**. 2. Enter the email and role. 3. Select **Create invitation**. 4. Copy the token for the invitee. 5. The invitee opens `/accept-invitation`.

## 12. Error handling

`409` for an existing pending invitation; `400` for an expired or revoked token; `403` for a role above the caller's.

## 13. Security

Token is random, single-use and time-limited. Cross-tenant acceptance is rejected.

## 14. Testing

`tests/integration/test_phase2_management.py`. Verified in the browser: create, token display, pending row, revoke.

## 15. Limitations

No email delivery. Tokens are shown in the UI in development only.

## Related

* [Invitation workflow](../workflows/organization-workflow.md)
* [User management](user-management.md)
