"""Organization management endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from nexus_common.responses import ApiResponse
from nexus_contracts.auth import (
    MemberRead,
    OrganizationCreateRequest,
    OrganizationMemberRoleUpdateRequest,
    OrganizationRead,
    OrganizationUpdateRequest,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=ApiResponse[list[OrganizationRead]])
async def list_organizations(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.list_organizations(tenant.user_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[OrganizationRead])
async def create_organization(
    payload: OrganizationCreateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    org = await container.identity.create_organization(
        creator_user_id=tenant.user_id, name=payload.name
    )
    return envelope(org)


@router.get("/{organization_id}", response_model=ApiResponse[OrganizationRead])
async def get_organization(
    organization_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.get_organization(tenant, organization_id))


@router.patch("/{organization_id}", response_model=ApiResponse[OrganizationRead])
async def update_organization(
    organization_id: UUID,
    payload: OrganizationUpdateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.identity.update_organization(
            tenant, organization_id, name=payload.name
        )
    )


@router.delete("/{organization_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_organization(
    organization_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.delete_organization(tenant, organization_id)
    return None


@router.get("/{organization_id}/members", response_model=ApiResponse[list[MemberRead]])
async def list_org_members(
    organization_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    tenant.assert_organization_access(organization_id)
    return envelope(await container.identity.list_members(tenant))


@router.patch("/{organization_id}/members/{user_id}", response_model=ApiResponse[dict])
async def update_org_member_role(
    organization_id: UUID,
    user_id: UUID,
    payload: OrganizationMemberRoleUpdateRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    await container.identity.update_org_member_role(tenant, organization_id, user_id, payload.role)
    return envelope({"updated": True})


@router.delete("/{organization_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_org_member(
    organization_id: UUID,
    user_id: UUID,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> None:
    await container.identity.remove_org_member(tenant, organization_id, user_id)
    return None
