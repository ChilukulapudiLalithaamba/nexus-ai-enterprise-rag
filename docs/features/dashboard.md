# Dashboard

## 1. Purpose

Give a user one place to see whether the workspace is ready.

## 2. User access

Every authenticated member.

## 3. Where to find it

**Overview** (`/dashboard`), the landing page after login.

## 4. Frontend implementation

`app/(app)/dashboard/page.tsx` with stat cards, recent jobs, conversations and readiness.

## 5. Backend implementation

Composes document, ingestion, conversation and health services through the gateway.

## 6. Database implementation

`documents`, `ingestion_jobs`, `conversations`, plus readiness checks.

## 7. API integration

`GET /documents`, `GET /ingestion/jobs`, `GET /chat/conversations`, `GET /health/ready`.

## 8. Workflow

Parallel loads → cards render counts, lists and component status.

## 9. Inputs and outputs

Output: counts, recent items and readiness status.

## 10. Dependencies

All read services.

## 11. How to use

Sign in; the dashboard opens at `/dashboard`.

## 12. Error handling

A failed card shows its own error with retry.

## 13. Security

Every request is tenant-scoped.

## 14. Testing

Browser verified; backend by the suite.

## 15. Limitations

No charts or historical trends; observability holds that data.

## Related

* [Dashboard guide](../user-guide/dashboard-guide.md)
* [First-time walkthrough](../workflows/first-time-setup.md)
