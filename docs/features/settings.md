# Settings

## 1. Purpose

Let a user manage their own account safely.

## 2. User access

Every authenticated member; only their own account.

## 3. Where to find it

**Settings** (`/settings`).

## 4. Frontend implementation

`app/(app)/settings/page.tsx`: profile, change password, theme, deployment info, permissions, sign-out and sign-out-all.

## 5. Backend implementation

`POST /auth/change-password`, `POST /auth/logout-all`, `GET /auth/me`.

## 6. Database implementation

`users`, `refresh_tokens`.

## 7. API integration

Change password body `{"current_password","new_password"}`; logout-all returns `{"revoked_tokens"}`.

## 8. Workflow

Submit password → verify current → hash new → revoke all sessions → return to login.

## 9. Inputs and outputs

Output: success message; sessions revoked.

## 10. Dependencies

Identity service.

## 11. How to use

1. Open **Settings**. 2. Change the password or select **Sign out of all devices** and confirm.

## 12. Error handling

`401` wrong current password; `422` weak new password.

## 13. Security

Changing the password revokes every refresh token, including the current one.

## 14. Testing

Auth tests cover change password and logout-all. The dialog was verified in the browser.

## 15. Limitations

No profile photo, notification preferences or API keys.

## Related

* [Settings guide](../user-guide/settings-guide.md)
* [Authentication](authentication.md)
