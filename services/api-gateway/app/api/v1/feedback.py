"""Answer and execution feedback endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from nexus_common.responses import ApiResponse
from nexus_contracts.feedback import FeedbackCreate, FeedbackSummary
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post(
    "",
    response_model=ApiResponse[dict],
    summary="Record feedback on a RAG answer or agent execution",
)
async def submit_feedback(
    payload: FeedbackCreate,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.feedback.submit(tenant, payload))


@router.get(
    "/summary",
    response_model=ApiResponse[FeedbackSummary],
    summary="Aggregate feedback for the current workspace",
)
async def feedback_summary(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.feedback.summary(tenant))
