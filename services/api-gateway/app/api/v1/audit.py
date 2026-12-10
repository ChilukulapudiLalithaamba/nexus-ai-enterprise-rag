"""Audit trail endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from nexus_common.pagination import Page, PageParams
from nexus_common.responses import ApiResponse
from nexus_contracts.audit import AuditEventRead
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant, pagination
from app.core.errors import envelope

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get(
    "/events",
    response_model=ApiResponse[Page[AuditEventRead]],
    summary="Audit events for the organization (organization and workspace admins)",
)
async def list_events(
    params: PageParams = Depends(pagination),
    action: str | None = Query(default=None, max_length=80),
    resource_type: str | None = Query(default=None, max_length=80),
    actor_id: UUID | None = Query(default=None),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    page = await container.audit_query.list_events(
        tenant,
        params=params,
        action=action,
        resource_type=resource_type,
        actor_id=actor_id,
    )
    return envelope(page)
