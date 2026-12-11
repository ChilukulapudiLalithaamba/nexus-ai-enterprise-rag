"""Document endpoints (v1): upload, list, detail, chunks, delete, re-index."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Path, Query, Response, UploadFile, status
from nexus_common.enums import DocumentStatus
from nexus_common.exceptions import PayloadTooLargeError, ValidationError
from nexus_common.pagination import Page, PageParams
from nexus_common.responses import ApiResponse
from nexus_contracts.documents import (
    ChunkRead,
    DocumentDetail,
    DocumentRead,
    DocumentVersionRead,
    ReprocessRequest,
    UploadAccepted,
)
from nexus_contracts.ingestion import IngestionJobRead, IngestionTriggerResponse
from nexus_contracts.retrieval import IndexStatus
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import get_container, get_tenant, pagination
from app.core.errors import envelope

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[UploadAccepted],
    summary="Upload a document (PDF, DOCX, TXT, MD, CSV, HTML)",
)
async def upload_document(
    file: UploadFile = File(description="The document to store and index"),
    title: str | None = Form(default=None, max_length=300),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    limit = container.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise PayloadTooLargeError(
            f"The file exceeds the {limit // (1024 * 1024)} MB limit.",
            details={"max_bytes": limit},
        )
    result = await container.documents.upload(
        tenant,
        filename=file.filename or "document",
        content_type=file.content_type,
        data=data,
        title=title,
    )
    return envelope(result)


@router.post(
    "/batch",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[list[UploadAccepted]],
    summary="Upload multiple documents",
)
async def upload_documents_batch(
    files: list[UploadFile] = File(description="Documents to store and index"),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    if not files:
        raise ValidationError("At least one file is required.")
    if len(files) > 20:
        raise ValidationError("Too many files in one batch.", details={"max_files": 20})
    results: list[UploadAccepted] = []
    for upload in files:
        limit = container.settings.max_upload_bytes
        data = await upload.read(limit + 1)
        if len(data) > limit:
            raise PayloadTooLargeError(
                f"The file exceeds the {limit // (1024 * 1024)} MB limit.",
                details={"max_bytes": limit, "filename": upload.filename},
            )
        result = await container.documents.upload(
            tenant,
            filename=upload.filename or "document",
            content_type=upload.content_type,
            data=data,
        )
        results.append(result)
    return envelope(results)


@router.get(
    "/{document_id}/download",
    summary="Download the original stored document",
)
async def download_document(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> Response:
    data, filename, content_type = await container.documents.download_document(tenant, document_id)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/{document_id}/versions",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[DocumentVersionRead],
    summary="Upload a new version without overwriting the previous one",
)
async def upload_version(
    document_id: UUID = Path(),
    file: UploadFile = File(description="The new document version"),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    limit = container.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise PayloadTooLargeError(
            f"The file exceeds the {limit // (1024 * 1024)} MB limit.",
            details={"max_bytes": limit},
        )
    version = await container.documents.upload_version(
        tenant,
        document_id,
        filename=file.filename or "document",
        content_type=file.content_type,
        data=data,
    )
    return envelope(version)


@router.post(
    "/{document_id}/versions/{version_number}/restore",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ApiResponse[DocumentVersionRead],
    summary="Restore an old version as a new current version",
)
async def restore_version(
    document_id: UUID = Path(),
    version_number: int = Path(ge=1),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    version = await container.documents.restore_version(
        tenant, document_id, version_number
    )
    return envelope(version)


@router.get(
    "/{document_id}/changes",
    response_model=ApiResponse[dict],
    summary="Deterministic differences between two versions",
)
async def get_changes(
    document_id: UUID = Path(),
    from_version: int = Query(ge=1),
    to_version: int | None = Query(default=None, ge=1),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    changes = await container.documents.get_changes(
        tenant, document_id, from_version=from_version, to_version=to_version
    )
    return envelope(changes)


@router.post(
    "/{document_id}/reprocess",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ApiResponse[IngestionTriggerResponse],
    summary="Process the current version again with optional chunking overrides",
)
async def reprocess(
    document_id: UUID = Path(),
    payload: ReprocessRequest | None = None,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    overrides = payload.model_dump(exclude_none=True) if payload else {}
    job_id = await container.documents.reprocess(
        tenant, document_id, processing_config=overrides
    )
    job = await container.ingestion.get_job(tenant, job_id)
    return envelope(
        IngestionTriggerResponse(job=job, accepted=True, message="Reprocessing queued.")
    )


@router.post(
    "/{document_id}/restore",
    response_model=ApiResponse[DocumentRead],
    summary="Restore an archived document",
)
async def restore_document(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.documents.restore_document(tenant, document_id))


@router.get(
    "/{document_id}/metadata",
    response_model=ApiResponse[DocumentRead],
    summary="Document metadata",
)
async def get_document_metadata(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.documents.get_document_metadata(tenant, document_id))


@router.post(
    "/{document_id}/archive",
    response_model=ApiResponse[DocumentRead],
    summary="Archive a document",
)
async def archive_document(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.documents.archive_document(tenant, document_id))


@router.get(
    "/{document_id}/processing-status",
    response_model=ApiResponse[DocumentRead],
    summary="Processing status of a document",
)
async def processing_status(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.documents.get_processing_status(tenant, document_id))


@router.get(
    "",
    response_model=ApiResponse[Page[DocumentRead]],
    summary="List documents in the current workspace",
)
async def list_documents(
    params: PageParams = Depends(pagination),
    search: str | None = Query(default=None, max_length=200),
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    workspace_id: UUID | None = Query(default=None),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    page = await container.documents.list_documents(
        tenant,
        params=params,
        search=search,
        status=status_filter,
        workspace_id=workspace_id,
    )
    return envelope(page)


@router.get(
    "/{document_id}",
    response_model=ApiResponse[DocumentDetail],
    summary="Document metadata and its versions",
)
async def get_document(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.documents.get_document(tenant, document_id))


@router.get(
    "/{document_id}/chunks",
    response_model=ApiResponse[list[ChunkRead]],
    summary="Chunks of a document (first 200 by default)",
)
async def list_chunks(
    document_id: UUID = Path(),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    chunks = await container.documents.list_chunks(
        tenant, document_id, limit=limit, offset=offset
    )
    return envelope(chunks)


@router.get(
    "/{document_id}/index-status",
    response_model=ApiResponse[IndexStatus],
    summary="How many chunks of this document are embedded and searchable",
)
async def index_status(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.retrieval.index_status(tenant, document_id))


@router.post(
    "/{document_id}/reindex",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ApiResponse[IngestionTriggerResponse],
    summary="Queue the latest version for ingestion again",
)
async def reindex(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    job_id = await container.documents.reindex(tenant, document_id)
    job = await container.ingestion.get_job(tenant, job_id)
    return envelope(
        IngestionTriggerResponse(job=job, accepted=True, message="Re-indexing queued.")
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-delete a document (it disappears from search)",
)
async def delete_document(
    document_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> Response:
    await container.documents.delete_document(tenant, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/jobs/latest",
    response_model=ApiResponse[list[IngestionJobRead]],
    summary="Recent ingestion jobs for this workspace",
    include_in_schema=False,
)
async def latest_jobs(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    jobs = await container.ingestion.list_jobs(tenant, limit=20)
    return envelope(jobs)
