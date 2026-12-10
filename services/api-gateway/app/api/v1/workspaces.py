"""Workspace management endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from nexus_common.responses import ApiResponse
from nexus_contracts.auth import (
    MembershipRead,
    WorkspaceCreateRequest,
    WorkspaceMemberRoleUpdateRequest,
    WorkspaceRead,
    WorkspaceUpdateRequest,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=ApiResponse[list[WorkspaceRead]])
async def list_workspaces(
    organization_id: UUID | None = Query(default=None),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.list_workspaces(tenant, organization_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[WorkspaceRead])
async def create_workspace(
    payload: WorkspaceCreateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.identity.create_workspace(
            tenant,
            organization_id=payload.organization_id,
            name=payload.name,
            description=payload.description,
        )
    )


@router.get("/{workspace_id}", response_model=ApiResponse[WorkspaceRead])
async def get_workspace(
    workspace_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.get_workspace(tenant, workspace_id))


@router.patch("/{workspace_id}", response_model=ApiResponse[WorkspaceRead])
async def update_workspace(
    workspace_id: UUID,
    payload: WorkspaceUpdateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.identity.update_workspace(
            tenant, workspace_id, name=payload.name, description=payload.description
        )
    )


@router.post("/{workspace_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
async def archive_workspace(
    workspace_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.archive_workspace(tenant, workspace_id)
    return None


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.delete_workspace(tenant, workspace_id)
    return None


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[MembershipRead])
async def add_workspace_member(
    workspace_id: UUID,
    payload: dict,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    from uuid import UUID as _UUID

    user_id = _UUID(payload["user_id"])
    role = payload.get("role", "member")
    from nexus_common.enums import Role

    return envelope(
        await container.identity.add_workspace_member(
            tenant, workspace_id, user_id=user_id, role=Role(role)
        )
    )


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_workspace_member(
    workspace_id: UUID,
    user_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.remove_workspace_member(tenant, workspace_id, user_id)
    return None


@router.patch("/{workspace_id}/members/{user_id}", response_model=ApiResponse[dict])
async def update_workspace_member_role(
    workspace_id: UUID,
    user_id: UUID,
    payload: WorkspaceMemberRoleUpdateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    await container.identity.update_workspace_member_role(tenant, workspace_id, user_id, payload.role)
    return envelope({"updated": True})
