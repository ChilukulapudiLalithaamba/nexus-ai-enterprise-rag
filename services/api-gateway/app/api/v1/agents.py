"""Multi-agent research and human approval endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from nexus_common.responses import ApiResponse
from nexus_contracts.agents import (
    AgentExecutionRead,
    AgentTraceStepRead,
    ApprovalDecision,
    ApprovalPolicyRead,
    ApprovalPolicyUpdate,
    ApprovalRead,
    ResearchRequest,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/agents", tags=["agents"])
approvals_router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.post(
    "/research",
    response_model=ApiResponse[AgentExecutionRead],
    summary="Run a bounded multi-agent research workflow",
)
async def research(
    payload: ResearchRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.start(tenant, payload))


@router.get(
    "/executions",
    response_model=ApiResponse[list[AgentExecutionRead]],
    summary="List agent executions in the current workspace",
)
async def list_executions(
    limit: int = Query(default=30, ge=1, le=100),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.list_executions(tenant, limit=limit))


@router.get(
    "/executions/{execution_id}",
    response_model=ApiResponse[AgentExecutionRead],
    summary="Get one agent execution, its plan and result",
)
async def get_execution(
    execution_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.get_execution(tenant, execution_id))


@router.post(
    "/executions/{execution_id}/cancel",
    response_model=ApiResponse[AgentExecutionRead],
    summary="Cancel a running or paused execution",
)
async def cancel_execution(
    execution_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.cancel(tenant, execution_id))


@router.get(
    "/executions/{execution_id}/trace",
    response_model=ApiResponse[list[AgentTraceStepRead]],
    summary="Replay the structured execution trace",
)
async def execution_trace(
    execution_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.trace(tenant, execution_id))


@router.get(
    "/approval-policy",
    response_model=ApiResponse[ApprovalPolicyRead],
    summary="Approval policy for the current workspace",
)
async def get_policy(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.policy(tenant))


@router.put(
    "/approval-policy",
    response_model=ApiResponse[ApprovalPolicyRead],
    summary="Update the workspace approval policy",
)
async def update_policy(
    payload: ApprovalPolicyUpdate,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.update_policy(tenant, payload))


@approvals_router.get(
    "",
    response_model=ApiResponse[list[ApprovalRead]],
    summary="List approval requests in the current workspace",
)
async def list_approvals(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|revision_requested|expired|cancelled)$"),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.list_approvals(tenant, status=status))


@approvals_router.get(
    "/{approval_id}",
    response_model=ApiResponse[ApprovalRead],
    summary="Get the evidence and proposed answer for one approval",
)
async def get_approval(
    approval_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.agents.get_approval(tenant, approval_id))


async def _decide(
    container: Container,
    tenant: TenantContext,
    approval_id: UUID,
    decision: str,
    payload: ApprovalDecision,
) -> dict:
    return envelope(await container.agents.decide(tenant, approval_id, decision, payload))


@approvals_router.post(
    "/{approval_id}/approve",
    response_model=ApiResponse[AgentExecutionRead],
    summary="Approve and resume the paused graph",
)
async def approve(
    approval_id: UUID = Path(),
    payload: ApprovalDecision | None = None,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return await _decide(
        container, tenant, approval_id, "approve", payload or ApprovalDecision()
    )


@approvals_router.post(
    "/{approval_id}/reject",
    response_model=ApiResponse[AgentExecutionRead],
    summary="Reject the proposed answer",
)
async def reject(
    approval_id: UUID = Path(),
    payload: ApprovalDecision | None = None,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return await _decide(
        container, tenant, approval_id, "reject", payload or ApprovalDecision()
    )


@approvals_router.post(
    "/{approval_id}/revise",
    response_model=ApiResponse[AgentExecutionRead],
    summary="Request changes and resume with a needs-revision result",
)
async def revise(
    approval_id: UUID = Path(),
    payload: ApprovalDecision | None = None,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return await _decide(
        container, tenant, approval_id, "revise", payload or ApprovalDecision()
    )
