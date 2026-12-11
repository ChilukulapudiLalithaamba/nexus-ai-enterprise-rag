"""Document application service.

Use-cases: upload (validated + hashed + deduplicated), new version, restore,
change detection, reprocessing, list, detail, chunks, archive/restore and safe
delete. Text extraction and indexing are delegated to the ingestion service
through the :class:`IngestionEnqueuer` port.
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import DocumentStatus, Permission
from nexus_common.exceptions import ConflictError, NotFoundError, ValidationError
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

DUPLICATE_POLICIES = ("reject", "reuse", "version")

#: Processing options accepted by the reprocess endpoint.
PROCESSING_KEYS = {
    "chunk_size",
    "chunk_overlap",
    "min_chunk_chars",
    "max_chunk_chars",
    "max_chunks_per_document",
    "strategy",
    "separators",
    "language",
    "parent_child",
    "parent_chunk_size",
    "child_chunk_size",
}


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
        force: bool = False,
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
        duplicate_policy: str = "reuse",
    ) -> None:
        self._database = database
        self._storage = storage
        self._validator = validator
        self._ingestion = ingestion
        self._audit: AuditWriter = audit or NullAuditWriter()
        policy = (duplicate_policy or "reuse").strip().lower()
        if policy not in DUPLICATE_POLICIES:
            raise ValueError(f"DUPLICATE_POLICY must be one of {DUPLICATE_POLICIES}")
        self._duplicate_policy = policy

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
                "Select a workspace before uploading documents.",
                code="workspace_required",
            )

        upload: ValidatedUpload = self._validator.validate(filename, content_type, data)

        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            duplicate = await repository.find_by_hash(
                tenant.workspace_id,
                upload.sha256,
                organization_id=tenant.organization_id,
            )
            if duplicate is not None:
                if self._duplicate_policy == "reject":
                    raise ConflictError(
                        "An identical document already exists in this workspace.",
                        code="duplicate_document",
                        details={"document_id": str(duplicate.id)},
                    )
                if self._duplicate_policy == "reuse":
                    logger.info(
                        "duplicate upload reused",
                        extra={"document_id": str(duplicate.id), "sha256": upload.sha256},
                    )
                    return UploadAccepted(
                        document=self._to_read(duplicate),
                        ingestion_job_id=None,
                        duplicate=True,
                    )
                # policy == "version": record the upload as a new version.
                versions = await repository.list_versions(duplicate.id)
                latest = max(versions, key=lambda item: item.version) if versions else None
                version = await self._add_version(
                    repository,
                    duplicate,
                    upload,
                    storage_key=None,
                    parent_version_id=latest.id if latest else None,
                )
                document_id = duplicate.id
                version_id = version.id
                document_read = self._to_read(duplicate)
                workspace_id = duplicate.workspace_id
                logger.info(
                    "duplicate upload recorded as version",
                    extra={
                        "document_id": str(duplicate.id),
                        "version": version.version,
                        "sha256": upload.sha256,
                    },
                )
                job_id = await self._enqueue(
                    tenant, document_id, version_id, workspace_id
                )
                return UploadAccepted(
                    document=document_read, ingestion_job_id=job_id, duplicate=True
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
                    processing_config={},
                )
            )
            storage_key = self._storage_key(
                tenant.organization_id, tenant.workspace_id, document.id, 1, upload.filename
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
                    is_current=False,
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

        job_id = await self._enqueue(tenant, document_id, version_id, tenant.workspace_id)
        if job_id is not None:
            # Inline ingestion already finished: report the current status
            # instead of the pre-ingestion snapshot.
            async with self._database.read_only() as session:
                refreshed = await DocumentRepository(session).get(document_id)
                if refreshed is not None:
                    document_read = self._to_read(refreshed)
        return UploadAccepted(document=document_read, ingestion_job_id=job_id, duplicate=False)

    async def upload_version(
        self,
        tenant: TenantContext,
        document_id: UUID,
        *,
        filename: str,
        content_type: str | None,
        data: bytes,
    ) -> DocumentVersionRead:
        """Add a new version without overwriting any previous version."""
        tenant.require(Permission.DOCUMENT_CREATE)
        upload = self._validator.validate(filename, content_type, data)

        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            workspace_id = document.workspace_id
            versions = await repository.list_versions(document.id)
            latest = max(versions, key=lambda version: version.version) if versions else None
            if latest is not None and latest.sha256 == upload.sha256:
                raise ConflictError(
                    "The new version has the same content as an existing version.",
                    code="version_unchanged",
                    details={"version": latest.version},
                )
            version = await self._add_version(
                repository,
                document,
                upload,
                storage_key=None,
                parent_version_id=latest.id if latest else None,
            )
            version_id = version.id
            version_number = version.version
            document.status = DocumentStatus.QUEUED
            await self._audit.write(
                action="document.version_created",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=document.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={
                    "version": version_number,
                    "parent_version_id": str(latest.id) if latest else None,
                    "sha256": upload.sha256,
                },
            )

        await self._enqueue(tenant, document_id, version_id, workspace_id)
        async with self._database.read_only() as session:
            stored = await DocumentRepository(session).get_version(version_id)
            if stored is None:  # pragma: no cover - defensive
                raise NotFoundError("The new version could not be read back.")
            return self._to_version_read(stored)

    # --------------------------------------------------------------- versions
    async def restore_version(
        self, tenant: TenantContext, document_id: UUID, version_number: int
    ) -> DocumentVersionRead:
        """Make an old version current again by creating a new version.

        History is append-only: the old rows stay untouched, the restored
        content is a new version that references its source.
        """
        tenant.require(Permission.DOCUMENT_INGEST)
        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            workspace_id = document.workspace_id
            source = await repository.get_version_by_number(document.id, version_number)
            if source is None:
                raise NotFoundError("The requested version does not exist.")
            versions = await repository.list_versions(document.id)
            latest = max(versions, key=lambda version: version.version) if versions else None
            next_number = (latest.version if latest else 0) + 1
            version = DocumentVersion(
                document_id=document.id,
                version=next_number,
                storage_key=source.storage_key,
                content_type=source.content_type,
                size_bytes=source.size_bytes,
                sha256=source.sha256,
                created_at=utcnow(),
                parent_version_id=latest.id if latest else None,
                restored_from_version_id=source.id,
                is_current=False,
            )
            repository.session.add(version)
            await repository.session.flush()
            version_id = version.id
            document.status = DocumentStatus.QUEUED
            document.restored_at = utcnow()
            await self._audit.write(
                action="document.version_restored",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=document.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={
                    "restored_from_version": version_number,
                    "new_version": next_number,
                },
            )

        await self._enqueue(tenant, document_id, version_id, workspace_id)
        async with self._database.read_only() as session:
            stored = await DocumentRepository(session).get_version(version_id)
            if stored is None:  # pragma: no cover - defensive
                raise NotFoundError("The restored version could not be read back.")
            return self._to_version_read(stored)

    async def get_changes(
        self,
        tenant: TenantContext,
        document_id: UUID,
        *,
        from_version: int,
        to_version: int | None = None,
    ) -> dict[str, Any]:
        """Deterministic difference between two stored versions."""
        from ingestion_service.application.change_detection import summarize_changes

        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            previous = await repository.get_version_by_number(document.id, from_version)
            if previous is None:
                raise NotFoundError("The source version does not exist.")
            if to_version is None:
                current = await repository.get_version_by_number(
                    document.id, document.current_version
                )
            else:
                current = await repository.get_version_by_number(document.id, to_version)
            if current is None:
                raise NotFoundError("The target version does not exist.")
            previous_chunks = await repository.list_version_chunks(previous.id)
            current_chunks = await repository.list_version_chunks(current.id)
            result = summarize_changes(
                previous_chunks,
                current_chunks,
                previous_metadata=previous.extracted_metadata or {},
                current_metadata=current.extracted_metadata or {},
            )
            result["from_version"] = previous.version
            result["to_version"] = current.version
            return result

    async def reprocess(
        self,
        tenant: TenantContext,
        document_id: UUID,
        *,
        processing_config: dict[str, Any] | None = None,
    ) -> UUID:
        """Run the pipeline again, optionally with new chunking settings."""
        tenant.require(Permission.DOCUMENT_INGEST)
        if self._ingestion is None:
            raise ConflictError(
                "Ingestion is not configured on this deployment.",
                code="ingestion_unavailable",
            )
        overrides = dict(processing_config or {})
        unknown = sorted(set(overrides) - PROCESSING_KEYS)
        if unknown:
            raise ValidationError(
                "Unknown processing options.",
                details={"unknown": unknown, "allowed": sorted(PROCESSING_KEYS)},
            )

        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            version = await repository.get_version_by_number(
                document.id, document.current_version
            )
            if version is None:
                versions = await repository.list_versions(document.id)
                if not versions:
                    raise NotFoundError("The document has no stored version.")
                version = max(versions, key=lambda item: item.version)
            document.processing_config = {**(document.processing_config or {}), **overrides}
            document.status = DocumentStatus.QUEUED
            version_id = version.id
            workspace_id = document.workspace_id

        return await self._ingestion.enqueue(
            document_id=document_id,
            document_version_id=version_id,
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            requested_by=tenant.user_id,
            force=True,
        )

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
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    char_count=chunk.char_count,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    section_heading=chunk.section_heading,
                    block_type=chunk.block_type,
                    parent_chunk_id=chunk.parent_chunk_id,
                    chunk_id=chunk.chunk_id,
                    checksum=chunk.checksum,
                    source_location=chunk.source_location or {},
                    is_parent=chunk.is_parent,
                )
                for chunk in chunks
            ]

    async def reindex(self, tenant: TenantContext, document_id: UUID) -> UUID:
        """Queue the latest stored version for ingestion again."""
        tenant.require(Permission.DOCUMENT_INGEST)
        if self._ingestion is None:
            raise ConflictError(
                "Ingestion is not configured on this deployment.",
                code="ingestion_unavailable",
            )
        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            versions = await repository.list_versions(document.id)
            if not versions:
                raise NotFoundError("The document has no stored version.")
            latest: DocumentVersion = max(versions, key=lambda version: version.version)
            version_id = latest.id
            workspace_id = document.workspace_id

        return await self._ingestion.enqueue(
            document_id=document_id,
            document_version_id=version_id,
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            requested_by=tenant.user_id,
        )

    # --------------------------------------------------------------- download
    async def download_document(
        self, tenant: TenantContext, document_id: UUID
    ) -> tuple[bytes, str, str]:
        tenant.require(Permission.DOCUMENT_READ)
        async with self._database.read_only() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            versions = await repository.list_versions(document.id)
        if not versions:
            raise NotFoundError("The document has no stored version.")
        latest = max(versions, key=lambda version: version.version)
        data = await self._storage.read(latest.storage_key)
        return data, document.filename, latest.content_type

    # --------------------------------------------------------------- metadata
    async def get_document_metadata(
        self, tenant: TenantContext, document_id: UUID
    ) -> DocumentRead:
        detail = await self.get_document(tenant, document_id)
        return detail.document

    # ------------------------------------------------------- archive / restore
    async def archive_document(self, tenant: TenantContext, document_id: UUID) -> DocumentRead:
        tenant.require(Permission.DOCUMENT_DELETE)
        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            document.status = DocumentStatus.ARCHIVED
            await self._audit.write(
                action="document.archived",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=document.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"filename": document.filename},
            )
            return self._to_read(document)

    async def restore_document(
        self, tenant: TenantContext, document_id: UUID
    ) -> DocumentRead:
        """Bring an archived document back to its last successful state."""
        tenant.require(Permission.DOCUMENT_DELETE)
        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            versions = await repository.list_versions(document.id)
            processed = [version for version in versions if version.ingested_at is not None]
            document.status = (
                DocumentStatus.EXTRACTED if processed else DocumentStatus.UPLOADED
            )
            await self._audit.write(
                action="document.restored",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=document.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"filename": document.filename},
            )
            return self._to_read(document)

    # ---------------------------------------------------- processing status
    async def get_processing_status(
        self, tenant: TenantContext, document_id: UUID
    ) -> DocumentRead:
        return await self.get_document_metadata(tenant, document_id)

    # ---------------------------------------------------------------- delete
    async def delete_document(self, tenant: TenantContext, document_id: UUID) -> None:
        """Soft-delete the document and clean up chunks and stored files."""
        tenant.require(Permission.DOCUMENT_DELETE)
        async with self._database.transaction() as session:
            repository = DocumentRepository(session)
            document = await self._get_document(repository, tenant, document_id)
            versions = await repository.list_versions(document.id)
            document.deleted_at = utcnow()
            # Chunks are derived data: remove them so search cannot see them.
            await repository.delete_chunks_for_document(document.id)
            await self._audit.write(
                action="document.deleted",
                resource_type="document",
                resource_id=str(document.id),
                organization_id=tenant.organization_id,
                workspace_id=document.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"filename": document.filename, "versions": len(versions)},
            )
        # Storage is external to the transaction: delete after the commit and
        # ignore missing files so a retry can finish the cleanup.
        for version in versions:
            try:
                await self._storage.delete(version.storage_key)
            except Exception:  # pragma: no cover - storage adapter specific
                logger.warning(
                    "could not delete stored file",
                    extra={"storage_key": version.storage_key},
                )

    # --------------------------------------------------------------- helpers
    async def _add_version(
        self,
        repository: DocumentRepository,
        document: Document,
        upload: ValidatedUpload,
        *,
        storage_key: str | None,
        parent_version_id: UUID | None,
    ) -> DocumentVersion:
        versions = await repository.list_versions(document.id)
        next_number = (max(version.version for version in versions) if versions else 0) + 1
        key = storage_key or self._storage_key(
            document.organization_id,
            document.workspace_id,
            document.id,
            next_number,
            upload.filename,
        )
        if storage_key is None:
            await self._storage.save(key, upload.data)
        version = await repository.add_version(
            DocumentVersion(
                document_id=document.id,
                version=next_number,
                storage_key=key,
                content_type=upload.mime_type,
                size_bytes=upload.size_bytes,
                sha256=upload.sha256,
                created_at=utcnow(),
                parent_version_id=parent_version_id,
                is_current=False,
            )
        )
        document.status = DocumentStatus.QUEUED
        return version

    async def _enqueue(
        self,
        tenant: TenantContext,
        document_id: UUID,
        version_id: UUID,
        workspace_id: UUID,
    ) -> UUID | None:
        if self._ingestion is None:
            return None
        return await self._ingestion.enqueue(
            document_id=document_id,
            document_version_id=version_id,
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            requested_by=tenant.user_id,
        )

    async def _get_document(
        self, repository: DocumentRepository, tenant: TenantContext, document_id: UUID
    ) -> Document:
        document = await repository.get(document_id)
        if document is None or document.organization_id != tenant.organization_id:
            raise NotFoundError("Document not found.")
        tenant.assert_workspace_access(document.workspace_id)
        return document

    @staticmethod
    def _storage_key(
        organization_id: UUID,
        workspace_id: UUID,
        document_id: UUID,
        version: int,
        filename: str,
    ) -> str:
        return (
            f"{organization_id}/{workspace_id}/{document_id}/v{version}/{filename}"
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
            duplicate_of_document_id=document.duplicate_of_document_id,
            last_processed_version=document.last_processed_version,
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
            parent_version_id=version.parent_version_id,
            is_current=version.is_current,
            parser_version=version.parser_version,
            processing_duration_ms=version.processing_duration_ms,
            extracted_metadata=version.extracted_metadata or {},
            change_summary=version.change_summary or {},
            restored_from_version_id=version.restored_from_version_id,
        )


def preview(text: str) -> str:
    return snippet(text, length=160)


__all__ = ["DUPLICATE_POLICIES", "DocumentService", "IngestionEnqueuer", "preview"]
