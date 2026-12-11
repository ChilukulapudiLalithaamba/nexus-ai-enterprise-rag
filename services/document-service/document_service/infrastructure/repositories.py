"""Repository layer for documents, versions and chunks."""

from __future__ import annotations

from uuid import UUID

from nexus_common.enums import DocumentStatus
from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, document_id: UUID, *, include_deleted: bool = False) -> Document | None:
        stmt = select(Document).where(Document.id == document_id)
        if not include_deleted:
            stmt = stmt.where(Document.deleted_at.is_(None))
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def find_by_hash(
        self, workspace_id: UUID, sha256: str, *, organization_id: UUID | None = None
    ) -> Document | None:
        """Duplicate lookup is always scoped by workspace; org is a safety net."""
        stmt = select(Document).where(
            Document.workspace_id == workspace_id,
            Document.sha256 == sha256,
            Document.deleted_at.is_(None),
        )
        if organization_id is not None:
            stmt = stmt.where(Document.organization_id == organization_id)
        return (await self.session.execute(stmt)).scalars().first()

    async def get_version(self, version_id: UUID) -> DocumentVersion | None:
        stmt = select(DocumentVersion).where(DocumentVersion.id == version_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_version_by_number(
        self, document_id: UUID, version_number: int
    ) -> DocumentVersion | None:
        stmt = select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.version == version_number,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_version_chunks(self, version_id: UUID) -> list[DocumentChunk]:
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version_id)
            .order_by(DocumentChunk.ordinal.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def delete_chunks_for_document(self, document_id: UUID) -> None:
        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        await self.session.flush()

    async def list_documents(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID | None,
        search: str | None,
        status: DocumentStatus | None,
        offset: int,
        limit: int,
    ) -> list[Document]:
        stmt = self._filtered(organization_id, workspace_id, search, status)
        stmt = stmt.order_by(Document.created_at.desc()).offset(offset).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def count(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID | None,
        search: str | None,
        status: DocumentStatus | None,
    ) -> int:
        stmt = self._filtered(organization_id, workspace_id, search, status).with_only_columns(
            func.count(Document.id)
        )
        return int((await self.session.execute(stmt)).scalar_one())

    def _filtered(
        self,
        organization_id: UUID,
        workspace_id: UUID | None,
        search: str | None,
        status: DocumentStatus | None,
    ) -> Select[tuple[Document]]:
        stmt = select(Document).where(
            Document.organization_id == organization_id, Document.deleted_at.is_(None)
        )
        if workspace_id is not None:
            stmt = stmt.where(Document.workspace_id == workspace_id)
        if status is not None:
            stmt = stmt.where(Document.status == status)
        if search:
            pattern = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Document.title).like(pattern),
                    func.lower(Document.filename).like(pattern),
                )
            )
        return stmt

    async def add(self, document: Document) -> Document:
        self.session.add(document)
        await self.session.flush()
        return document

    async def add_version(self, version: DocumentVersion) -> DocumentVersion:
        self.session.add(version)
        await self.session.flush()
        return version

    async def list_versions(self, document_id: UUID) -> list[DocumentVersion]:
        stmt = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_chunks(
        self, document_id: UUID, *, limit: int = 200, offset: int = 0
    ) -> list[DocumentChunk]:
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.ordinal.asc())
            .offset(offset)
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def count_chunks(self, document_id: UUID) -> int:
        stmt = (
            select(func.count(DocumentChunk.id))
            .where(DocumentChunk.document_id == document_id)
        )
        return int((await self.session.execute(stmt)).scalar_one())


__all__ = ["DocumentRepository"]
