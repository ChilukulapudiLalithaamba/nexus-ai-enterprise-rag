"""Embedding and vector index endpoints (v1).

Read endpoints report counts and model identity. Write endpoints queue a job;
they never expose vectors and never accept tenant identifiers from the client.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from nexus_common.responses import ApiResponse
from nexus_contracts.embeddings import (
    EmbeddingDocumentStatus,
    EmbeddingHealth,
    EmbeddingJobRead,
    EmbeddingPurgeResult,
    EmbeddingWorkspaceStatus,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/embeddings", tags=["embeddings"])


@router.get(
    "/health",
    response_model=ApiResponse[EmbeddingHealth],
    summary="Embedding provider, model and index diagnostics",
)
async def embedding_health(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.health())


@router.get(
    "/index",
    response_model=ApiResponse[EmbeddingWorkspaceStatus],
    summary="Vector index state of the current workspace",
)
async def workspace_index(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.workspace_status(tenant))


@router.post(
    "/index/rebuild",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ApiResponse[EmbeddingJobRead],
    summary="Re-embed every current chunk in the workspace",
)
async def rebuild_index(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.queue_rebuild(tenant))


@router.post(
    "/index/purge",
    response_model=ApiResponse[EmbeddingPurgeResult],
    summary="Delete vectors of superseded versions and removed documents",
)
async def purge_index(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    deleted = await container.embedding_index.purge_obsolete(tenant)
    return envelope(EmbeddingPurgeResult(deleted=deleted))


@router.get(
    "/documents/{document_id}",
    response_model=ApiResponse[EmbeddingDocumentStatus],
    summary="Embedding coverage of one document",
)
async def document_embeddings(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.document_status(tenant, document_id))


@router.post(
    "/documents/{document_id}",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ApiResponse[EmbeddingJobRead],
    summary="Embed the current version of a document without re-parsing it",
)
async def index_document(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.queue_document(tenant, document_id))


@router.get(
    "/jobs",
    response_model=ApiResponse[list[EmbeddingJobRead]],
    summary="Recent embedding jobs in the workspace",
)
async def list_jobs(
    document_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    jobs = await container.embedding_index.list_jobs(
        tenant, document_id=document_id, limit=limit
    )
    return envelope(jobs)


@router.get(
    "/jobs/{job_id}",
    response_model=ApiResponse[EmbeddingJobRead],
    summary="Embedding job status and statistics",
)
async def get_job(
    job_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.get_job(tenant, job_id))


@router.post(
    "/jobs/{job_id}/retry",
    response_model=ApiResponse[EmbeddingJobRead],
    summary="Retry a failed embedding job",
)
async def retry_job(
    job_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.embedding_index.retry_job(tenant, job_id))
