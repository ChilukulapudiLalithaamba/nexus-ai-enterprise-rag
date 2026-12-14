# Audit history

## 1. Purpose

Answer who did what, when and with which outcome.

## 2. User access

`audit:read` (`org_admin`, `workspace_admin`).

## 3. Where to find it

**Activity & audit** (`/audit`).

## 4. Frontend implementation

Newest-first event table with actor, action, resource and outcome.

## 5. Backend implementation

`audit_service` and `nexus_common/audit.py`; writes share the caller's transaction.

## 6. Database implementation

`audit_events`.

## 7. API integration

`GET /audit/events?page=1&size=50`.

## 8. Workflow

Service action → audit write in the same transaction → listing query by tenant.

## 9. Inputs and outputs

Output: id, actor, action, resource type and id, outcome, request id, detail, time.

## 10. Dependencies

Audit service.

## 11. How to use

Open **Activity & audit** and read the events.

## 12. Error handling

`403` without permission.

## 13. Security

Tenant-scoped; append-only by design.

## 14. Testing

`tests/integration/test_evaluation_and_audit.py`. Verified in the browser? No; API covered by tests.

## 15. Limitations

No export or SIEM forwarding.

## Related

* [Administrator workflow](../workflows/administrator-workflow.md)
* [Observability](observability.md)
