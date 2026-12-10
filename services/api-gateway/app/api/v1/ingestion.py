"""Ingestion job endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from nexus_common.responses import ApiResponse
from nexus_contracts.ingestion import IngestionJobRead
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


@router.get(
    "/jobs",
    response_model=ApiResponse[list[IngestionJobRead]],
    summary="List recent ingestion jobs in this workspace",
)
async def list_jobs(
    document_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    jobs = await container.ingestion.list_jobs(
        tenant, document_id=document_id, limit=limit
    )
    return envelope(jobs)


@router.get(
    "/jobs/{job_id}",
    response_model=ApiResponse[IngestionJobRead],
    summary="Ingestion job status and statistics",
)
async def get_job(
    job_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.ingestion.get_job(tenant, job_id))


@router.post(
    "/jobs/{job_id}/retry",
    response_model=ApiResponse[IngestionJobRead],
    summary="Retry a failed ingestion job",
)
async def retry_job(
    job_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.ingestion.retry(tenant, job_id))
