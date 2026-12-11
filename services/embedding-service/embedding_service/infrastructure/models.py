"""Embedding service models: vectors, index state and embedding jobs.

Table ownership: embedding service. The service writes ``chunk_embeddings`` and
reads ``documents``, ``document_versions`` and ``document_chunks`` (owned by the
document service). ``document_chunks.embedding`` keeps a search-ready copy for
the v1 retrievers; ``chunk_embeddings`` is the versioned record of truth.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.constants import DEFAULT_EMBEDDING_DIMENSIONS
from nexus_common.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import EmbeddingVector, UTCDateTime
from nexus_common.enums import EmbeddingIndexStatus, EmbeddingJobKind, IngestionState
from sqlalchemy.orm import Mapped, mapped_column


def _index_status_type() -> sa.Enum:
    return sa.Enum(
        EmbeddingIndexStatus,
        name="embedding_index_status",
        native_enum=False,
        length=16,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


def _job_kind_type() -> sa.Enum:
    return sa.Enum(
        EmbeddingJobKind,
        name="embedding_job_kind",
        native_enum=False,
        length=16,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


def _job_state_type() -> sa.Enum:
    return sa.Enum(
        IngestionState,
        name="embedding_job_state",
        native_enum=False,
        length=16,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class ChunkEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One stored vector for one chunk under one model configuration.

    The unique constraint makes a second embedding for the same chunk, model and
    model version impossible, even under concurrent workers.
    """

    __tablename__ = "chunk_embeddings"
    __table_args__ = (
        sa.UniqueConstraint(
            "chunk_id",
            "embedding_model",
            "embedding_model_version",
            name="uq_chunk_embeddings_chunk_model",
        ),
        sa.Index("ix_chunk_embeddings_organization_id", "organization_id"),
        sa.Index("ix_chunk_embeddings_workspace_id", "workspace_id"),
        sa.Index("ix_chunk_embeddings_document_id", "document_id"),
        sa.Index("ix_chunk_embeddings_document_version_id", "document_version_id"),
        sa.Index("ix_chunk_embeddings_content_checksum", "content_checksum"),
    )

    chunk_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_version_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    embedding_provider: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    embedding_model: Mapped[str] = mapped_column(sa.String(160), nullable=False)
    embedding_model_version: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    embedding_dimension: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        EmbeddingVector(DEFAULT_EMBEDDING_DIMENSIONS), nullable=False
    )
    content_checksum: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    chunk_checksum: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    source_chars: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    embedding_metadata: Mapped[dict[str, Any]] = mapped_column(
        sa.JSON, nullable=False, default=dict
    )


class EmbeddingIndex(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """State of the vector index for one workspace and model configuration."""

    __tablename__ = "embedding_indexes"
    __table_args__ = (
        sa.UniqueConstraint(
            "organization_id", "workspace_id", "name", name="uq_embedding_indexes_scope_name"
        ),
        sa.Index("ix_embedding_indexes_workspace_id", "workspace_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(sa.String(64), nullable=False, default="default")
    embedding_provider: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    embedding_model: Mapped[str] = mapped_column(sa.String(160), nullable=False)
    embedding_model_version: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    embedding_dimension: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    index_type: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="hnsw")
    index_parameters: Mapped[dict[str, Any]] = mapped_column(
        sa.JSON, nullable=False, default=dict
    )
    status: Mapped[EmbeddingIndexStatus] = mapped_column(
        _index_status_type(), nullable=False, default=EmbeddingIndexStatus.EMPTY
    )
    active_embeddings: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    stale_embeddings: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    last_built_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_error: Mapped[str | None] = mapped_column(sa.String(1000), nullable=True)


class EmbeddingJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A background embedding task, separate from parsing jobs."""

    __tablename__ = "embedding_jobs"
    __table_args__ = (
        sa.Index("ix_embedding_jobs_workspace_id", "workspace_id"),
        sa.Index("ix_embedding_jobs_document_id", "document_id"),
        sa.Index("ix_embedding_jobs_state", "state"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[EmbeddingJobKind] = mapped_column(_job_kind_type(), nullable=False)
    requested_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    state: Mapped[IngestionState] = mapped_column(
        _job_state_type(), nullable=False, default=IngestionState.PENDING
    )
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=3)
    error_message: Mapped[str | None] = mapped_column(sa.String(1000), nullable=True)
    stats: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


EMBEDDING_TABLES: tuple[str, ...] = (
    ChunkEmbedding.__tablename__,
    EmbeddingIndex.__tablename__,
    EmbeddingJob.__tablename__,
)

__all__ = [
    "EMBEDDING_TABLES",
    "ChunkEmbedding",
    "EmbeddingIndex",
    "EmbeddingJob",
]
