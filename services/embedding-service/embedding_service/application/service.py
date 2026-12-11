"""Tenant-facing embedding service.

The API gateway calls this class. It resolves the document *inside* the caller's
organization and workspace before any embedding work starts, so a client-supplied
identifier can never select another tenant's data.
"""

from __future__ import annotations

from uuid import UUID

from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import EmbeddingJobKind, IngestionState, Permission
from nexus_common.exceptions import ConflictError, NotFoundError
from nexus_contracts.embeddings import (
    EmbeddingDocumentStatus,
    EmbeddingHealth,
    EmbeddingIndexRead,
    EmbeddingJobRead,
    EmbeddingWorkspaceStatus,
)
from nexus_security.tenant import TenantContext

from embedding_service.application.indexer import EmbeddingIndexer
from embedding_service.application.jobs import EmbeddingJobService
from embedding_service.infrastructure.models import EmbeddingJob
from embedding_service.infrastructure.repositories import EmbeddingRepository


class EmbeddingService:
    def __init__(
        self,
        database: Database,
        indexer: EmbeddingIndexer,
        jobs: EmbeddingJobService,
        *,
        audit: AuditWriter | None = None,
    ) -> None:
        self._database = database
        self._indexer = indexer
        self._jobs = jobs
        self._audit: AuditWriter = audit or NullAuditWriter()

    # ----------------------------------------------------------- read status
    async def document_status(
        self, tenant: TenantContext, document_id: UUID
    ) -> EmbeddingDocumentStatus:
        tenant.require(Permission.DOCUMENT_READ)
        document = await self._authorized_document(tenant, document_id)
        status = await self._indexer.status(
            organization_id=tenant.organization_id,
            workspace_id=document.workspace_id,
            document_id=document.id,
        )
        return EmbeddingDocumentStatus(
            document_id=document.id,
            chunk_count=int(status["chunk_count"]),
            embedded_chunks=int(status["embedded_chunks"]),
            ready=bool(status["ready"]),
            model=self._indexer.provider.model,
            model_version=self._indexer.provider.version,
            dimension=self._indexer.provider.dimensions,
            index=EmbeddingIndexRead.model_validate(status["index"]),
        )

    async def workspace_status(self, tenant: TenantContext) -> EmbeddingWorkspaceStatus:
        tenant.require(Permission.DOCUMENT_READ)
        workspace_id = self._require_workspace(tenant)
        status = await self._indexer.status(
            organization_id=tenant.organization_id, workspace_id=workspace_id
        )
        return EmbeddingWorkspaceStatus(
            chunk_count=int(status["chunk_count"]),
            embedded_chunks=int(status["embedded_chunks"]),
            ready=bool(status["ready"]),
            model=self._indexer.provider.model,
            model_version=self._indexer.provider.version,
            dimension=self._indexer.provider.dimensions,
            index=EmbeddingIndexRead.model_validate(status["index"]),
        )

    async def health(self) -> EmbeddingHealth:
        return EmbeddingHealth.model_validate(await self._indexer.health())

    # ------------------------------------------------------------- indexing
    async def queue_document(
        self, tenant: TenantContext, document_id: UUID
    ) -> EmbeddingJobRead:
        tenant.require(Permission.DOCUMENT_INGEST)
        document = await self._authorized_document(tenant, document_id)
        job_id = await self._jobs.enqueue(
            organization_id=tenant.organization_id,
            workspace_id=document.workspace_id,
            kind=EmbeddingJobKind.DOCUMENT,
            document_id=document.id,
            requested_by=tenant.user_id,
        )
        await self._audit.write(
            action="embedding.queued",
            resource_type="document",
            resource_id=str(document.id),
            organization_id=tenant.organization_id,
            workspace_id=document.workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={"job_id": str(job_id), "model": self._indexer.provider.model},
        )
        return await self._job_read(tenant, job_id)

    async def queue_rebuild(self, tenant: TenantContext) -> EmbeddingJobRead:
        tenant.require(Permission.DOCUMENT_INGEST)
        workspace_id = self._require_workspace(tenant)
        job_id = await self._jobs.enqueue(
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            kind=EmbeddingJobKind.WORKSPACE,
            requested_by=tenant.user_id,
        )
        await self._audit.write(
            action="embedding.rebuild_queued",
            resource_type="workspace",
            resource_id=str(workspace_id),
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={"job_id": str(job_id), "model": self._indexer.provider.model},
        )
        return await self._job_read(tenant, job_id)

    # ------------------------------------------------------------------ jobs
    async def list_jobs(
        self,
        tenant: TenantContext,
        *,
        document_id: UUID | None = None,
        limit: int = 20,
    ) -> list[EmbeddingJobRead]:
        tenant.require(Permission.DOCUMENT_READ)
        workspace_id = self._require_workspace(tenant)
        jobs = await self._jobs.list(
            organization_id=tenant.organization_id,
            workspace_id=workspace_id,
            document_id=document_id,
            limit=limit,
        )
        return [self._to_read(job) for job in jobs]

    async def get_job(self, tenant: TenantContext, job_id: UUID) -> EmbeddingJobRead:
        tenant.require(Permission.DOCUMENT_READ)
        job = await self._jobs.get(job_id)
        if job is None or job.organization_id != tenant.organization_id:
            raise NotFoundError("Embedding job not found.")
        tenant.assert_workspace_access(job.workspace_id)
        return self._to_read(job)

    async def retry_job(self, tenant: TenantContext, job_id: UUID) -> EmbeddingJobRead:
        tenant.require(Permission.DOCUMENT_INGEST)
        job = await self._jobs.get(job_id)
        if job is None or job.organization_id != tenant.organization_id:
            raise NotFoundError("Embedding job not found.")
        tenant.assert_workspace_access(job.workspace_id)
        await self._jobs.retry(job_id)
        return await self.get_job(tenant, job_id)

    # ----------------------------------------------------------------- purge
    async def purge_obsolete(self, tenant: TenantContext) -> int:
        tenant.require(Permission.DOCUMENT_INGEST)
        workspace_id = self._require_workspace(tenant)
        return await self._jobs.purge(
            organization_id=tenant.organization_id, workspace_id=workspace_id
        )

    # --------------------------------------------------------------- helpers
    async def _authorized_document(self, tenant: TenantContext, document_id: UUID):
        async with self._database.read_only() as session:
            document = await EmbeddingRepository(session).get_document(
                document_id,
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
            )
        if document is None:
            raise NotFoundError("Document not found.")
        tenant.assert_workspace_access(document.workspace_id)
        return document

    @staticmethod
    def _require_workspace(tenant: TenantContext) -> UUID:
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before using the embedding index.",
                code="workspace_required",
            )
        return tenant.workspace_id

    async def _job_read(self, tenant: TenantContext, job_id: UUID) -> EmbeddingJobRead:
        job = await self._jobs.get(job_id)
        if job is None:  # pragma: no cover - just created
            raise NotFoundError("Embedding job not found.")
        return self._to_read(job)

    @staticmethod
    def _to_read(job: EmbeddingJob) -> EmbeddingJobRead:
        return EmbeddingJobRead(
            id=job.id,
            kind=EmbeddingJobKind(job.kind),
            document_id=job.document_id,
            state=IngestionState(job.state),
            attempts=job.attempts,
            max_attempts=job.max_attempts,
            error_message=job.error_message,
            stats=job.stats or {},
            started_at=job.started_at,
            finished_at=job.finished_at,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )


__all__ = ["EmbeddingService"]
