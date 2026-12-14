# Research workflow

## 1. Purpose

Give a user a complete, reviewable research result.

## 2. User access

`agent:run`, `agent:read`.

## 3. Where to find it

**Research & agents** page.

## 4. Frontend implementation

Research page with progress status, result, gaps, verification and trace.

## 5. Backend implementation

Agent service and the approval policy check.

## 6. Database implementation

`agent_executions`, `agent_steps`, `agent_approvals`.

## 7. API integration

`POST /agents/research`, `GET /agents/executions/{id}`, `GET .../trace`, `POST .../cancel`.

## 8. Workflow

Submit → run or pause for approval → on approval finish → result and trace available.

## 9. Inputs and outputs

Output result includes answer, claims, citations, gaps, confidence, verification status and approval id.

## 10. Dependencies

Agent service, approvals.

## 11. How to use

1. Open **Research & agents**. 2. Ask a comparison question. 3. Review the trace. 4. If paused, open **Approval center**.

## 12. Error handling

Paused runs show `awaiting_approval`; cancelling sets `cancelled`.

## 13. Security

Same tenant rules as chat; trace excludes document text.

## 14. Testing

`tests/integration/test_agents_api.py`. Verified live: pause, approve, completion.

## 15. Limitations

No background worker; runs execute in the API process.

## Related

* [Research workflow](../workflows/agent-research-workflow.md)
* [Research guide](../user-guide/research-guide.md)
