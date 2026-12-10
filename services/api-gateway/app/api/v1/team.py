"""Team management endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from nexus_common.responses import ApiResponse
from nexus_contracts.auth import InviteMemberRequest, MemberRead
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/team", tags=["team"])


@router.get(
    "/members",
    response_model=ApiResponse[list[MemberRead]],
    summary="Members of the current organization",
)
async def list_members(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.list_members(tenant))


@router.post(
    "/members",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[MemberRead],
    summary="Add a member (organization admin only)",
)
async def invite_member(
    payload: InviteMemberRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    member = await container.identity.invite_member(
        tenant,
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        workspace_id=payload.workspace_id,
        password=payload.password,
    )
    return envelope(member)
