"""Observability endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from nexus_common.responses import ApiResponse
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get(
    "/health",
    response_model=ApiResponse[dict],
    summary="Database and service health for the current deployment",
)
async def observability_health(
    container: Container = Depends(get_container),
) -> dict:
    return envelope(await container.observability.health())


@router.get(
    "/metrics",
    response_model=ApiResponse[dict],
    summary="Tenant-scoped operational counters",
)
async def observability_metrics(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.observability.metrics(tenant))
