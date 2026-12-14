# Approval workflow

## Purpose

Show the human gate and the state changes it causes.

## Actors and permissions

`approval:decide`; the requester sees the status.

## Preconditions

An agent run reached a result that the policy marks as review-required.

## Steps

1. The execution becomes `awaiting_approval` and an approval row is created.
2. The reviewer opens **Approval center** or the bell notification.
3. The reviewer reads plan, evidence, proposed answer and citations.
4. The reviewer selects **Approve** with an optional note.
5. The graph resumes and the execution becomes `completed`.
6. The result becomes available on the research page.

## Internal flow

Approval status `pending → approved`; execution `awaiting_approval →
completed`. The decision, reviewer, note and time are stored. A second decision
returns `409 approval_decided`; expiry returns `409`.

## Expected result

A recorded decision and a released result, with the trace intact.

## Common errors

`409` already decided or expired, `404` wrong tenant, `403` without the permission.

## Related

* [Human approval](../features/human-approval.md)
* [Approvals guide](../user-guide/approvals-guide.md)
