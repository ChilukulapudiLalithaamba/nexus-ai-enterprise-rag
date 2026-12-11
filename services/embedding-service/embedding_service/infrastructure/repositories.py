"""Tenant-scoped reads and writes for embeddings, index state and jobs.

Every query that can return tenant data carries ``organization_id`` and
``workspace_id`` in its ``WHERE`` clause. Filtering after loading rows is a bug
waiting to happen, so it is never done here.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

import sqlalchemy as sa
from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion
from nexus_common.enums import DocumentStatus, IngestionState
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from embedding_service.infrastructure.models import (
    ChunkEmbedding,
    EmbeddingIndex,
    EmbeddingJob,
)


def _active_document() -> sa.ColumnElement[bool]:
    return sa.and_(
        Document.deleted_at.is_(None),
        Document.status != DocumentStatus.ARCHIVED,
    )


def _current_chunk_ids(
    *, organization_id: UUID, workspace_id: UUID, document_id: UUID | None = None
) -> sa.Select[tuple[UUID]]:
    statement = (
        sa.select(DocumentChunk.id)
        .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.workspace_id == workspace_id,
            DocumentVersion.is_current.is_(True),
            _active_document(),
        )
    )
    if document_id is not None:
        statement = statement.where(DocumentChunk.document_id == document_id)
    return statement


class EmbeddingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------- documents
    async def get_document(
        self, document_id: UUID, *, organization_id: UUID, workspace_id: UUID | None
    ) -> Document | None:
        statement = sa.select(Document).where(
            Document.id == document_id,
            Document.organization_id == organization_id,
            Document.deleted_at.is_(None),
        )
        if workspace_id is not None:
            statement = statement.where(Document.workspace_id == workspace_id)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list_document_ids(
        self, *, organization_id: UUID, workspace_id: UUID
    ) -> list[UUID]:
        statement = (
            sa.select(Document.id)
            .where(
                Document.organization_id == organization_id,
                Document.workspace_id == workspace_id,
                _active_document(),
            )
            .order_by(Document.created_at.asc())
        )
        return list((await self.session.execute(statement)).scalars().all())

    async def current_chunks(
        self, *, organization_id: UUID, workspace_id: UUID, document_id: UUID
    ) -> list[DocumentChunk]:
        statement = (
            sa.select(DocumentChunk)
            .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.organization_id == organization_id,
                DocumentChunk.workspace_id == workspace_id,
                DocumentVersion.is_current.is_(True),
            )
            .order_by(DocumentChunk.ordinal.asc())
        )
        return list((await self.session.execute(statement)).scalars().all())

    # ------------------------------------------------------------ embeddings
    async def existing_for_chunks(
        self, chunk_ids: Sequence[UUID], *, model: str, model_version: str
    ) -> dict[UUID, ChunkEmbedding]:
        if not chunk_ids:
            return {}
        statement = sa.select(ChunkEmbedding).where(
            ChunkEmbedding.chunk_id.in_(list(chunk_ids)),
            ChunkEmbedding.embedding_model == model,
            ChunkEmbedding.embedding_model_version == model_version,
        )
        rows = (await self.session.execute(statement)).scalars().all()
        return {row.chunk_id: row for row in rows}

    async def delete_for_chunks(
        self, chunk_ids: Sequence[UUID], *, model: str, model_version: str
    ) -> None:
        if not chunk_ids:
            return
        await self.session.execute(
            sa.delete(ChunkEmbedding).where(
                ChunkEmbedding.chunk_id.in_(list(chunk_ids)),
                ChunkEmbedding.embedding_model == model,
                ChunkEmbedding.embedding_model_version == model_version,
            )
        )

    async def add_all(self, rows: Sequence[ChunkEmbedding]) -> None:
        for row in rows:
            self.session.add(row)
        await self.session.flush()

    async def delete_for_version(self, version_id: UUID) -> None:
        await self.session.execute(
            sa.delete(ChunkEmbedding).where(ChunkEmbedding.document_version_id == version_id)
        )

    async def delete_for_document(
        self, document_id: UUID, *, organization_id: UUID, workspace_id: UUID
    ) -> int:
        result = cast(
            "CursorResult[Any]",
            await self.session.execute(
                sa.delete(ChunkEmbedding).where(
                    ChunkEmbedding.document_id == document_id,
                    ChunkEmbedding.organization_id == organization_id,
                    ChunkEmbedding.workspace_id == workspace_id,
                )
            ),
        )
        return int(result.rowcount or 0)

    async def delete_obsolete(self, *, organization_id: UUID, workspace_id: UUID) -> int:
        """Drop vectors that belong to a superseded version or a removed document."""
        current = _current_chunk_ids(organization_id=organization_id, workspace_id=workspace_id)
        result = cast(
            "CursorResult[Any]",
            await self.session.execute(
                sa.delete(ChunkEmbedding).where(
                    ChunkEmbedding.organization_id == organization_id,
                    ChunkEmbedding.workspace_id == workspace_id,
                    ChunkEmbedding.chunk_id.not_in(current),
                )
            ),
        )
        return int(result.rowcount or 0)

    async def delete_obsolete_for_document(
        self, document_id: UUID, *, organization_id: UUID, workspace_id: UUID
    ) -> int:
        """Drop vectors for this document that are not on its current version."""
        current = _current_chunk_ids(
            organization_id=organization_id,
            workspace_id=workspace_id,
            document_id=document_id,
        )
        result = cast(
            "CursorResult[Any]",
            await self.session.execute(
                sa.delete(ChunkEmbedding).where(
                    ChunkEmbedding.document_id == document_id,
                    ChunkEmbedding.organization_id == organization_id,
                    ChunkEmbedding.workspace_id == workspace_id,
                    ChunkEmbedding.chunk_id.not_in(current),
                )
            ),
        )
        return int(result.rowcount or 0)

    async def delete_other_models(
        self, *, organization_id: UUID, workspace_id: UUID, model: str, model_version: str
    ) -> int:
        """Remove vectors produced by a previous model configuration."""
        result = cast(
            "CursorResult[Any]",
            await self.session.execute(
                sa.delete(ChunkEmbedding).where(
                    ChunkEmbedding.organization_id == organization_id,
                    ChunkEmbedding.workspace_id == workspace_id,
                    sa.or_(
                        ChunkEmbedding.embedding_model != model,
                        ChunkEmbedding.embedding_model_version != model_version,
                    ),
                )
            ),
        )
        return int(result.rowcount or 0)

    async def count_current_chunks(
        self, *, organization_id: UUID, workspace_id: UUID, document_id: UUID | None = None
    ) -> int:
        statement = sa.select(sa.func.count(DocumentChunk.id)).where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.id.in_(
                _current_chunk_ids(
                    organization_id=organization_id,
                    workspace_id=workspace_id,
                    document_id=document_id,
                )
            ),
        )
        return int((await self.session.execute(statement)).scalar_one())

    async def count_active(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        model: str,
        model_version: str,
        document_id: UUID | None = None,
    ) -> int:
        statement = sa.select(sa.func.count(ChunkEmbedding.id)).where(
            ChunkEmbedding.organization_id == organization_id,
            ChunkEmbedding.workspace_id == workspace_id,
            ChunkEmbedding.embedding_model == model,
            ChunkEmbedding.embedding_model_version == model_version,
            ChunkEmbedding.chunk_id.in_(
                _current_chunk_ids(
                    organization_id=organization_id,
                    workspace_id=workspace_id,
                    document_id=document_id,
                )
            ),
        )
        return int((await self.session.execute(statement)).scalar_one())

    async def count_stale(self, *, organization_id: UUID, workspace_id: UUID) -> int:
        current = _current_chunk_ids(organization_id=organization_id, workspace_id=workspace_id)
        statement = sa.select(sa.func.count(ChunkEmbedding.id)).where(
            ChunkEmbedding.organization_id == organization_id,
            ChunkEmbedding.workspace_id == workspace_id,
            ChunkEmbedding.chunk_id.not_in(current),
        )
        return int((await self.session.execute(statement)).scalar_one())

    async def list_records(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        document_id: UUID | None = None,
        limit: int = 100,
    ) -> list[ChunkEmbedding]:
        statement = sa.select(ChunkEmbedding).where(
            ChunkEmbedding.organization_id == organization_id,
            ChunkEmbedding.workspace_id == workspace_id,
        )
        if document_id is not None:
            statement = statement.where(ChunkEmbedding.document_id == document_id)
        statement = statement.order_by(ChunkEmbedding.created_at.desc()).limit(limit)
        return list((await self.session.execute(statement)).scalars().all())

    # ------------------------------------------------------------------ index
    async def get_index(
        self, *, organization_id: UUID, workspace_id: UUID, name: str = "default"
    ) -> EmbeddingIndex | None:
        statement = sa.select(EmbeddingIndex).where(
            EmbeddingIndex.organization_id == organization_id,
            EmbeddingIndex.workspace_id == workspace_id,
            EmbeddingIndex.name == name,
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def upsert_index(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        name: str,
        values: dict[str, object],
    ) -> EmbeddingIndex:
        index = await self.get_index(
            organization_id=organization_id, workspace_id=workspace_id, name=name
        )
        if index is None:
            index = EmbeddingIndex(
                organization_id=organization_id,
                workspace_id=workspace_id,
                name=name,
                **values,
            )
            self.session.add(index)
        else:
            for key, value in values.items():
                setattr(index, key, value)
        await self.session.flush()
        return index

    async def list_indexes(self, *, organization_id: UUID) -> list[EmbeddingIndex]:
        statement = sa.select(EmbeddingIndex).where(
            EmbeddingIndex.organization_id == organization_id
        )
        return list((await self.session.execute(statement)).scalars().all())


class EmbeddingJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, job: EmbeddingJob) -> EmbeddingJob:
        self.session.add(job)
        await self.session.flush()
        return job

    async def get(self, job_id: UUID) -> EmbeddingJob | None:
        statement = sa.select(EmbeddingJob).where(EmbeddingJob.id == job_id)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def find_active(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        kind: str,
        document_id: UUID | None,
    ) -> EmbeddingJob | None:
        statement = (
            sa.select(EmbeddingJob)
            .where(
                EmbeddingJob.organization_id == organization_id,
                EmbeddingJob.workspace_id == workspace_id,
                EmbeddingJob.kind == kind,
                EmbeddingJob.document_id.is_(document_id)
                if document_id is None
                else EmbeddingJob.document_id == document_id,
                EmbeddingJob.state.in_([IngestionState.PENDING, IngestionState.RUNNING]),
            )
            .order_by(EmbeddingJob.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        document_id: UUID | None = None,
        limit: int = 20,
    ) -> list[EmbeddingJob]:
        statement = sa.select(EmbeddingJob).where(
            EmbeddingJob.organization_id == organization_id,
            EmbeddingJob.workspace_id == workspace_id,
        )
        if document_id is not None:
            statement = statement.where(EmbeddingJob.document_id == document_id)
        statement = statement.order_by(EmbeddingJob.created_at.desc()).limit(limit)
        return list((await self.session.execute(statement)).scalars().all())


__all__ = ["EmbeddingJobRepository", "EmbeddingRepository"]
