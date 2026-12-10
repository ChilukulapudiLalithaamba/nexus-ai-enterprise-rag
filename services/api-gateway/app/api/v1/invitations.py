"""Invitation endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from nexus_common.responses import ApiResponse
from nexus_contracts.auth import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationRead,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_optional_tenant, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.get("", response_model=ApiResponse[list[InvitationRead]])
async def list_invitations(
    organization_id: UUID | None = Query(default=None),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.list_invitations(tenant, organization_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[InvitationRead])
async def create_invitation(
    payload: InvitationCreateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.identity.create_invitation(
            tenant,
            organization_id=payload.organization_id,
            workspace_id=payload.workspace_id,
            email=payload.email,
            role=payload.role,
            expires_in_days=payload.expires_in_days,
        )
    )


async def _accept(container, payload_token, payload, tenant):
    user_id = tenant.user_id if tenant is not None else None
    email = tenant.email if tenant is not None else None
    membership = await container.identity.accept_invitation(
        token=payload_token,
        user_id=user_id,
        email=email,
        full_name=payload.full_name if payload else None,
        password=payload.password if payload else None,
    )
    return envelope({"membership": membership.model_dump(mode="json")})


@router.post("/accept", response_model=ApiResponse[dict])
async def accept_invitation_body(
    payload: InvitationAcceptRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext | None = Depends(get_optional_tenant),
) -> dict:
    return await _accept(container, payload.token, payload, tenant)


@router.post("/{token}/accept", response_model=ApiResponse[dict])
async def accept_invitation_path(
    token: str,
    payload: InvitationAcceptRequest | None = None,
    container: Container = Depends(get_container),
    tenant: TenantContext | None = Depends(get_optional_tenant),
) -> dict:
    t = token
    if payload is not None and payload.token:
        t = payload.token
    return await _accept(container, t, payload, tenant)


@router.post("/{invitation_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invitation_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.revoke_invitation(tenant, invitation_id)
    return None


@router.post("/{invitation_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_invitation(
    invitation_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.reject_invitation(tenant, invitation_id)
    return None
