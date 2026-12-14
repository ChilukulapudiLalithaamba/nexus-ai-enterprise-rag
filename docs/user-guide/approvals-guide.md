# Approvals guide

**Approval center** (`/approvals`) lists workflow results that need a human
decision.

## Review a request

1. Open **Approval center**.
2. Select a pending item.
3. Read the action type, risk level, plan, evidence and proposed answer.
4. Check the citations.
5. Select **Approve**, **Reject** or **Request revision**.
6. Add a note that explains the decision.

## What happens next

| Decision | Approval status | Execution status |
| --- | --- | --- |
| Approve | `approved` | `completed` |
| Reject | `rejected` | `rejected` |
| Request revision | `revision_requested` | `needs_revision` |
| Expired | `expired` | `expired` |

## Permissions

Only roles with `approval:decide` can decide. The default policy grants it to
`org_admin` and `workspace_admin`.

## Related

* [Approval workflow](../workflows/approval-workflow.md)
* [Human approval feature](../features/human-approval.md)
