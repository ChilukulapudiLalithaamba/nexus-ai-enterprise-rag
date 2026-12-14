# Notifications

## 1. Purpose

Tell reviewers that work is waiting.

## 2. User access

Users with `approval:decide` see the approval notification.

## 3. Where to find it

Bell button in the header.

## 4. Frontend implementation

`components/layout/notifications.tsx` polls pending approvals every 30 seconds.

## 5. Backend implementation

`GET /approvals?status=pending`.

## 6. Database implementation

`agent_approvals`.

## 7. API integration

`GET /approvals?status=pending`.

## 8. Workflow

Poll → count pending → show a badge and item in the dropdown.

## 9. Inputs and outputs

Output: count and a short label.

## 10. Dependencies

Approval API.

## 11. How to use

Select the bell to see pending approvals.

## 12. Error handling

Fetch failures are ignored silently; the rest of the app continues.

## 13. Security

Only the caller's approvals are counted.

## 14. Testing

Not separately tested; the endpoint is covered by approval tests.

## 15. Limitations

No email, push or real-time delivery; it is a poll.

## Related

* [Human approval](human-approval.md)
* [Approvals guide](../user-guide/approvals-guide.md)
