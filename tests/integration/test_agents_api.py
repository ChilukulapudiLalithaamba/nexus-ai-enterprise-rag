"""End-to-end multi-agent research, approval and trace API tests."""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

import httpx
from agent_service.infrastructure.models import AgentApproval
from nexus_common.time import utcnow

from conftest import BACKUP_TEXT, RETENTION_TEXT, register_account, upload_text

CONFLICT_TEXT = (
    "Data retention policy. Customer documents are retained for 730 days after upload. "
    "A deletion request is processed within 30 days."
)

COMPLEX_QUESTION = (
    "Compare the data retention policy across documents and identify conflicts"
)
SIMPLE_QUESTION = "How long are customer documents retained?"


async def _seed(account) -> None:
    await upload_text(account, "retention-policy.txt", RETENTION_TEXT)
    await upload_text(account, "backup-guide.txt", BACKUP_TEXT)
    await upload_text(account, "retention-archive.txt", CONFLICT_TEXT)


async def _research(account, question: str = SIMPLE_QUESTION) -> dict:
    response = await account.post("/api/v1/agents/research", json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()["data"]


async def test_simple_research_returns_grounded_result_and_trace(account) -> None:
    await _seed(account)
    execution = await _research(account)
    assert execution["status"] == "completed", execution["result"]
    assert execution["mode"] == "simple"
    assert execution["result"]["claims"]
    assert execution["result"]["citations"]
    assert execution["result"]["verification_status"] == "PASS"
    assert execution["trace_steps"] >= 5

    trace = await account.get(f"/api/v1/agents/executions/{execution['id']}/trace")
    assert trace.status_code == 200
    steps = trace.json()["data"]
    assert [step["node"] for step in steps] == [
        "supervisor",
        "research",
        "citation",
        "verification",
        "synthesis",
    ]
    assert all(step["status"] == "ok" for step in steps)
    assert all("question" not in step["input_summary"] for step in steps)


async def test_complex_research_pauses_for_approval_and_resumes(account) -> None:
    await _seed(account)
    execution = await _research(account, COMPLEX_QUESTION)
    assert execution["status"] == "awaiting_approval"
    assert execution["risk_level"] == "high"
    assert execution["approval_id"]

    pending = await account.get("/api/v1/approvals?status=pending")
    assert pending.status_code == 200
    approvals = pending.json()["data"]
    assert len(approvals) == 1
    approval = approvals[0]
    assert approval["proposed_answer"]
    assert approval["plan"] and approval["evidence"]
    assert approval["execution_id"] == execution["id"]

    approved = await account.post(
        f"/api/v1/approvals/{approval['id']}/approve", json={"note": "grounded"}
    )
    assert approved.status_code == 200, approved.text
    resumed = approved.json()["data"]
    assert resumed["status"] == "completed"
    assert resumed["result"]["approval"]["decision"] == "approved"

    detail = await account.get(f"/api/v1/approvals/{approval['id']}")
    assert detail.json()["data"]["status"] == "approved"
    assert detail.json()["data"]["reviewer_email"]


async def test_reject_and_revision_are_persisted(account) -> None:
    await _seed(account)
    rejected_execution = await _research(account, COMPLEX_QUESTION)
    rejected = await account.post(
        f"/api/v1/approvals/{rejected_execution['approval_id']}/reject",
        json={"note": "not enough evidence"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["status"] == "rejected"
    assert "rejected" in rejected.json()["data"]["result"]["answer"]

    revised_execution = await _research(account, COMPLEX_QUESTION)
    revised = await account.post(
        f"/api/v1/approvals/{revised_execution['approval_id']}/revise",
        json={"note": "cite the archive version"},
    )
    assert revised.status_code == 200
    assert revised.json()["data"]["status"] == "needs_revision"
    assert "requested changes" in revised.json()["data"]["result"]["answer"].lower()


async def test_approval_cannot_be_replayed(account) -> None:
    await _seed(account)
    execution = await _research(account, COMPLEX_QUESTION)
    approval_id = execution["approval_id"]
    first = await account.post(f"/api/v1/approvals/{approval_id}/approve")
    assert first.status_code == 200
    second = await account.post(f"/api/v1/approvals/{approval_id}/approve")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "approval_decided"


async def test_cancel_paused_execution_and_approval(account) -> None:
    await _seed(account)
    execution = await _research(account, COMPLEX_QUESTION)
    cancelled = await account.post(f"/api/v1/agents/executions/{execution['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "cancelled"

    approvals = await account.get("/api/v1/approvals")
    assert approvals.json()["data"][0]["status"] == "cancelled"
    decide = await account.post(
        f"/api/v1/approvals/{execution['approval_id']}/approve"
    )
    assert decide.status_code == 409


async def test_unknown_execution_and_approval_ids_are_not_found(account) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await account.get(f"/api/v1/agents/executions/{missing}")).status_code == 404
    assert (await account.get(f"/api/v1/approvals/{missing}")).status_code == 404
    assert (
        await account.post(f"/api/v1/approvals/{missing}/approve")
    ).status_code == 404
    assert (
        await account.post(f"/api/v1/agents/executions/{missing}/cancel")
    ).status_code == 404


async def test_executions_are_isolated_between_organizations(
    client: httpx.AsyncClient, account
) -> None:
    await _seed(account)
    execution = await _research(account)
    other = await register_account(
        client,
        email="other@example.com",
        organization_name="Other Org",
        workspace_name="Other Workspace",
    )
    assert (
        await other.get(f"/api/v1/agents/executions/{execution['id']}")
    ).status_code == 404
    assert (await other.get(f"/api/v1/agents/executions/{execution['id']}/trace")).status_code == 404
    assert (await other.get("/api/v1/approvals")).json()["data"] == []
    assert (await other.get("/api/v1/agents/executions")).json()["data"] == []


async def test_approval_from_another_tenant_cannot_be_decided(
    client: httpx.AsyncClient, account
) -> None:
    await _seed(account)
    execution = await _research(account, COMPLEX_QUESTION)
    other = await register_account(
        client,
        email="intruder@example.com",
        organization_name="Intruder Org",
        workspace_name="Intruder Workspace",
    )
    response = await other.post(
        f"/api/v1/approvals/{execution['approval_id']}/approve"
    )
    assert response.status_code == 404


async def test_idempotency_key_prevents_duplicate_execution(account) -> None:
    await _seed(account)
    payload = {"question": SIMPLE_QUESTION, "idempotency_key": "research-request-0001"}
    first = await account.post("/api/v1/agents/research", json=payload)
    second = await account.post("/api/v1/agents/research", json=payload)
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["data"]["id"] == second.json()["data"]["id"]
    listing = await account.get("/api/v1/agents/executions")
    assert len(listing.json()["data"]) == 1


async def test_expired_approval_cannot_be_decided(account, container) -> None:
    await _seed(account)
    execution = await _research(account, COMPLEX_QUESTION)
    async with container.database.transaction() as session:
        approval = await session.get(AgentApproval, UUID(execution["approval_id"]))
        assert approval is not None
        approval.expires_at = utcnow() - timedelta(minutes=1)
    response = await account.post(
        f"/api/v1/approvals/{execution['approval_id']}/approve"
    )
    assert response.status_code == 409
    detail = await account.get(f"/api/v1/approvals/{execution['approval_id']}")
    assert detail.json()["data"]["status"] == "expired"


async def test_approval_requires_a_role_named_by_the_policy(account) -> None:
    await _seed(account)
    await account.put(
        "/api/v1/agents/approval-policy",
        json={
            "enabled": True,
            "risk_levels": ["high"],
            "action_types": [],
            "required_roles": ["super_admin"],
            "expires_after_minutes": 60,
        },
    )
    execution = await _research(account, COMPLEX_QUESTION)
    denied = await account.post(
        f"/api/v1/approvals/{execution['approval_id']}/approve"
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"


async def test_workspace_approval_policy_can_disable_review(account) -> None:
    await _seed(account)
    policy = await account.get("/api/v1/agents/approval-policy")
    assert policy.status_code == 200
    assert policy.json()["data"]["enabled"] is True

    updated = await account.put(
        "/api/v1/agents/approval-policy",
        json={
            "enabled": False,
            "risk_levels": ["high"],
            "action_types": [],
            "required_roles": ["workspace_admin"],
            "expires_after_minutes": 60,
        },
    )
    assert updated.status_code == 200
    execution = await _research(account, COMPLEX_QUESTION)
    assert execution["status"] == "completed"
    assert execution["approval_id"] is None
