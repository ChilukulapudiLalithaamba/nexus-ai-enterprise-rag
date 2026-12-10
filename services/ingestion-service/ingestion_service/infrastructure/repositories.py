"""Repository for ingestion jobs and index writes.

The ingestion service is the only writer of ``document_chunks`` (the document
service owns the schema). Existing chunks for a version are replaced atomically.
"""

from __future__ import annotations

from uuid import UUID

from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion
from nexus_common.enums import DocumentStatus, IngestionState
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ingestion_service.infrastructure.models import IngestionJob


class IngestionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_job(self, job_id: UUID) -> IngestionJob | None:
        stmt = select(IngestionJob).where(IngestionJob.id == job_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_job_for_version(self, document_version_id: UUID) -> IngestionJob | None:
        stmt = select(IngestionJob).where(
            IngestionJob.document_version_id == document_version_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_jobs(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID | None,
        document_id: UUID | None = None,
        limit: int = 20,
    ) -> list[IngestionJob]:
        stmt = select(IngestionJob).where(IngestionJob.organization_id == organization_id)
        if workspace_id is not None:
            stmt = stmt.where(IngestionJob.workspace_id == workspace_id)
        if document_id is not None:
            stmt = stmt.where(IngestionJob.document_id == document_id)
        stmt = stmt.order_by(IngestionJob.created_at.desc()).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def add_job(self, job: IngestionJob) -> IngestionJob:
        self.session.add(job)
        await self.session.flush()
        return job

    async def get_document(self, document_id: UUID) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id, Document.deleted_at.is_(None)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_version(self, version_id: UUID) -> DocumentVersion | None:
        stmt = select(DocumentVersion).where(DocumentVersion.id == version_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def replace_chunks(self, version_id: UUID, chunks: list[DocumentChunk]) -> None:
        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_version_id == version_id)
        )
        for chunk in chunks:
            self.session.add(chunk)
        await self.session.flush()

    async def count_chunks(self, document_id: UUID) -> int:
        stmt = select(func.count(DocumentChunk.id)).where(
            DocumentChunk.document_id == document_id
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def mark_document(
        self, document_id: UUID, *, status: DocumentStatus, chunk_count: int | None = None
    ) -> None:
        document = await self.get_document(document_id)
        if document is None:
            return
        document.status = status
        if chunk_count is not None:
            document.chunk_count = chunk_count

    async def mark_version_ingested(self, version_id: UUID, *, at) -> None:
        version = await self.get_version(version_id)
        if version is not None:
            version.ingested_at = at

    async def pending_job_count(self) -> int:
        stmt = select(func.count(IngestionJob.id)).where(
            IngestionJob.state.in_([IngestionState.PENDING, IngestionState.RUNNING])
        )
        return int((await self.session.execute(stmt)).scalar_one())


__all__ = ["IngestionRepository"]
