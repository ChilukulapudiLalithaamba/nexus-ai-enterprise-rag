# Rejection workflow

## Purpose

Stop or correct a result that a reviewer does not accept.

## Actors and permissions

`approval:decide`.

## Preconditions

A pending approval exists.

## Steps

1. Open the pending approval.
2. Read the evidence and the proposed answer.
3. Select **Reject** to terminate, or **Request revision** to send it back.
4. Add a note that explains the decision.
5. The execution becomes `rejected` or `needs_revision`.

## Internal flow

Approval status becomes `rejected` or `revision_requested`. A rejected
run does not release its answer. `needs_revision` keeps the run open for a new
attempt, subject to the step and iteration bounds.

## Expected result

The result is not released; the reason and reviewer are recorded.

## Common errors

`409` already decided, `404` wrong tenant.

## Related

* [Human approval](../features/human-approval.md)
* [Approval center](../user-guide/approvals-guide.md)
