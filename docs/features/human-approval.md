# Human approval

## 1. Purpose

Keep a person in control of high-risk automation.

## 2. User access

`approval:decide` (`org_admin`, `workspace_admin` by default policy); `agent:read` views.

## 3. Where to find it

**Approval center** (`/approvals`) and notifications.

## 4. Frontend implementation

Approval list with status tabs, detail with plan, evidence, proposed answer, note field and three decisions.

## 5. Backend implementation

`agent_service` approval methods; policy from `approval_policies`.

## 6. Database implementation

`agent_approvals`, `approval_policies`.

## 7. API integration

`GET /approvals`, `GET /approvals/{id}`, `POST /approvals/{id}/approve|reject|revise`, `GET/PUT /agents/approval-policy`.

## 8. Workflow

Execution pauses → approval row → reviewer reads evidence → decision → graph resumes or terminates.

## 9. Inputs and outputs

Decision body `{"note":"..."}`; response is the updated execution.

## 10. Dependencies

Agent service, policy settings.

## 11. How to use

1. Open **Approval center**. 2. Select the pending item. 3. Read the evidence. 4. Select **Approve**, **Reject** or **Request revision**.

## 12. Error handling

`409 approval_decided`, `409 approval_expired`, `404` for another tenant's approval.

## 13. Security

Role and tenant checks before a decision; a second decision is refused.

## 14. Testing

`tests/integration/test_agents_api.py`, `tests/unit/test_agents_graph.py`. Verified live: pending approval, approve, completed.

## 15. Limitations

No email or chat notification delivery; the bell polls pending approvals.

## Related

* [Approval workflow](../workflows/approval-workflow.md)
* [Rejection workflow](../workflows/rejection-workflow.md)
