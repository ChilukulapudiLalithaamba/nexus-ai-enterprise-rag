"""Document application service.

Use-cases: upload (validated + hashed + deduplicated), list, detail, chunks,
soft delete. The service delegates text extraction and indexing to the
ingestion service through the :class:`IngestionEnqueuer` port.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import DocumentStatus, Permission
from nexus_common.exceptions import ConflictError, NotFoundError
from nexus_common.pagination import Page, PageParams
from nexus_common.text import snippet
from nexus_common.time import utcnow
from nexus_contracts.documents import (
    ChunkRead,
    DocumentDetail,
    DocumentRead,
    DocumentVersionRead,
    UploadAccepted,
)
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext

from document_service.application.validation import UploadValidator, ValidatedUpload
from document_service.infrastructure.models import Document, DocumentVersion
from document_service.infrastructure.repositories import DocumentRepository
from document_service.infrastructure.storage import StorageBackend

logger = get_logger(__name__)


class IngestionEnqueuer(Protocol):
    """Port implemented by the ingestion service."""

    async def enqueue(
        self,
        *,
        document_id: UUID,
        document_version_id: UUID,
        organization_id: UUID,
        workspace_id: UUID,
        requested_by: UUID | None = None,
    ) -> UUID: ...


class DocumentService:
    def __init__(
        self,
        database: Database,
        storage: StorageBackend,
        validator: UploadValidator,
        *,
        ingestion: IngestionEnqueuer | None = None,
        audit: AuditWriter | None = None,
    ) -> None:
        self._database = database
        self._storage = storage
        self._validator = validator
        self._ingestion = ingestion
        self._audit: AuditWriter = audit or NullAuditWriter()

    # ---------------------------------------------------------------- upload
    async def upload(
        self,
        tenant: TenantContext,
        *,
        filename: str,
        content_type: str | None,
        data: bytes,
        title: str | None = None,
    ) -> UploadAccepted:
        tenant.require(Permission.DOCUMENT_CREATE)
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before uploading documents.", code="workspace_required"
            )

        upload: ValidatedUpload = self._validator.validate(filename, content_type, data)

        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            duplicate = await repository.find_by_hash(tenant.workspace_id, upload.sha256)
            if duplicate is not None:
                logger.info(
                    "duplicate upload rejected",
                    extra={"document_id": str(duplicate.id), "sha256": upload.sha256},
                )
                return UploadAccepted(
                    document=self._to_read(duplicate), ingestion_job_id=None, duplicate=True
                )

            document = await repository.add(
                Document(
                    organization_id=tenant.organization_id,
                    workspace_id=tenant.workspace_id,
                    uploaded_by=tenant.user_id,
                    filename=upload.filename,
                    title=(title or upload.title)[:300],
                    mime_type=upload.mime_type,
                    size_bytes=upload.size_bytes,
                    sha256=upload.sha256,
                    status=DocumentStatus.UPLOADED,
                    current_version=1,
                    doc_metadata={"extension": upload.extension, "source": "upload"},
                )
            )
            storage_key = (
                f"{tenant.organization_id}/{tenant.workspace_id}/"
                f"{document.id}/v1/{upload.filename}"
            )
            await self._storage.save(storage_key, upload.data)

            version = await repository.add_version(
                DocumentVersion(
                    document_id=document.id,
                    version=1,
                    storage_key=storage_key,
                    content_type=upload.mime_type,
                    size_bytes=upload.size_bytes,
                    sha256=upload.sha256,
                    created_at=utcnow(),
                )
            )
            await self._audit.write(
                action="document.uploaded",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={
                    "filename": upload.filename,
                    "size_bytes": upload.size_bytes,
                    "sha256": upload.sha256,
                },
            )
            document_id = document.id
            version_id = version.id
            document_read = self._to_read(document)

        job_id: UUID | None = None
        if self._ingestion is not None:
            job_id = await self._ingestion.enqueue(
                document_id=document_id,
                document_version_id=version_id,
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                requested_by=tenant.user_id,
            )
            # Inline ingestion already finished: report the current status
            # instead of the pre-ingestion snapshot.
            async with self._database.read_only() as session:
                refreshed = await DocumentRepository(session).get(document_id)
                if refreshed is not None:
                    document_read = self._to_read(refreshed)
        return UploadAccepted(document=document_read, ingestion_job_id=job_id, duplicate=False)

    # ----------------------------------------------------------------- reads
    async def list_documents(
        self,
        tenant: TenantContext,
        *,
        params: PageParams,
        search: str | None = None,
        status: DocumentStatus | None = None,
        workspace_id: UUID | None = None,
    ) -> Page[DocumentRead]:
        tenant.require(Permission.DOCUMENT_READ)
        target_workspace = workspace_id or tenant.workspace_id
        if target_workspace is not None:
            tenant.assert_workspace_access(target_workspace)

        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            documents = await repository.list_documents(
                organization_id=tenant.organization_id,
                workspace_id=target_workspace,
                search=search,
                status=status,
                offset=params.offset,
                limit=params.limit,
            )
            total = await repository.count(
                organization_id=tenant.organization_id,
                workspace_id=target_workspace,
                search=search,
                status=status,
            )
            items = [self._to_read(document) for document in documents]
        return Page.build(items, page=params.page, size=params.size, total=total)

    async def get_document(self, tenant: TenantContext, document_id: UUID) -> DocumentDetail:
        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            document = await repository.get(document_id)
            if document is None or document.organization_id != tenant.organization_id:
                raise NotFoundError("Document not found.")
            tenant.assert_workspace_access(document.workspace_id)
            versions = await repository.list_versions(document.id)
            return DocumentDetail(
                document=self._to_read(document),
                versions=[self._to_version_read(version) for version in versions],
            )

    async def list_chunks(
        self, tenant: TenantContext, document_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> list[ChunkRead]:
        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            document = await repository.get(document_id)
            if document is None or document.organization_id != tenant.organization_id:
                raise NotFoundError("Document not found.")
            tenant.assert_workspace_access(document.workspace_id)
            chunks = await repository.list_chunks(document.id, limit=limit, offset=offset)
            return [
                ChunkRead(
                    id=chunk.id,
                    document_id=chunk.document_id,
                    document_version_id=chunk.document_version_id,
                    ordinal=chunk.ordinal,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    page_number=chunk.page_number,
                    section=chunk.section,
                )
                for chunk in chunks
            ]

    async def reindex(self, tenant: TenantContext, document_id: UUID) -> UUID:
        """Queue the latest stored version for ingestion again."""
        tenant.require(Permission.DOCUMENT_INGEST)
        if self._ingestion is None:
            raise ConflictError(
                "Ingestion is not configured on this deployment.", code="ingestion_unavailable"
            )
        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            document = await repository.get(document_id)
            if document is None or document.organization_id != tenant.organization_id:
                raise NotFoundError("Document not found.")
            tenant.assert_workspace_access(document.workspace_id)
            versions = await repository.list_versions(document.id)
            if not versions:
                raise NotFoundError("The document has no stored version.")
            latest: DocumentVersion = max(versions, key=lambda version: version.version)
            version_id = latest.id

        return await self._ingestion.enqueue(
            document_id=document_id,
            document_version_id=version_id,
            organization_id=tenant.organization_id,
            workspace_id=document.workspace_id,
            requested_by=tenant.user_id,
        )

    # ---------------------------------------------------------------- delete
    async def delete_document(self, tenant: TenantContext, document_id: UUID) -> None:
        tenant.require(Permission.DOCUMENT_DELETE)
        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await repository.get(document_id)
            if document is None or document.organization_id != tenant.organization_id:
                raise NotFoundError("Document not found.")
            tenant.assert_workspace_access(document.workspace_id)
            document.deleted_at = utcnow()
            await self._audit.write(
                action="document.deleted",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=document.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"filename": document.filename},
            )

    # --------------------------------------------------------------- mapping
    @staticmethod
    def _to_read(document: Document) -> DocumentRead:
        return DocumentRead(
            id=document.id,
            workspace_id=document.workspace_id,
            uploaded_by=document.uploaded_by,
            filename=document.filename,
            title=document.title,
            mime_type=document.mime_type,
            size_bytes=document.size_bytes,
            sha256=document.sha256,
            status=document.status,
            current_version=document.current_version,
            chunk_count=document.chunk_count,
            doc_metadata=document.doc_metadata or {},
            created_at=document.created_at,
            updated_at=document.updated_at,
        )

    @staticmethod
    def _to_version_read(version: DocumentVersion) -> DocumentVersionRead:
        return DocumentVersionRead(
            id=version.id,
            document_id=version.document_id,
            version=version.version,
            size_bytes=version.size_bytes,
            sha256=version.sha256,
            content_type=version.content_type,
            storage_key=version.storage_key,
            created_at=version.created_at,
            ingested_at=version.ingested_at,
        )


def preview(text: str) -> str:
    return snippet(text, length=160)


__all__ = ["DocumentService", "IngestionEnqueuer", "preview"]
