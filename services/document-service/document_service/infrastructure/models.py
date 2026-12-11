"""Document service models: documents, versions and chunks.

Table ownership: document service. The ingestion, retrieval and generation
services read ``documents`` and ``document_chunks`` but never own their schema.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.constants import DEFAULT_EMBEDDING_DIMENSIONS
from nexus_common.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import EmbeddingVector, UTCDateTime
from nexus_common.enums import DocumentStatus
from sqlalchemy.orm import Mapped, mapped_column


def _status_type() -> sa.Enum:
    return sa.Enum(
        DocumentStatus,
        name="document_status",
        native_enum=False,
        length=24,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class Document(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        sa.Index("ix_documents_workspace_id", "workspace_id"),
        sa.Index("ix_documents_organization_id", "organization_id"),
        sa.Index("ix_documents_sha256", "sha256"),
        sa.Index("ix_documents_status", "status"),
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
    uploaded_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    filename: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    title: Mapped[str] = mapped_column(sa.String(300), nullable=False)
    mime_type: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        _status_type(), nullable=False, default=DocumentStatus.UPLOADED
    )
    current_version: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=1)
    chunk_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    doc_metadata: Mapped[dict[str, Any]] = mapped_column(
        sa.JSON, nullable=False, default=dict
    )
    # Phase 3 additions: duplicate/version bookkeeping and processing config.
    duplicate_of_document_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    processing_config: Mapped[dict[str, Any]] = mapped_column(
        sa.JSON, nullable=False, default=dict
    )
    last_processed_version: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    restored_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class DocumentVersion(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        sa.UniqueConstraint("document_id", "version", name="uq_document_versions_number"),
        sa.Index("ix_document_versions_document_id", "document_id"),
    )

    document_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(sa.String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ingested_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # Phase 3 additions
    parent_version_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )
    is_current: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    parser_version: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    processing_duration_ms: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    extracted_metadata: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    change_summary: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    restored_from_version_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )


class DocumentChunk(UUIDPrimaryKeyMixin, Base):
    """A retrievable text unit with its embedding.

    On PostgreSQL ``embedding`` is a ``vector(384)`` column with an HNSW cosine
    index; on SQLite it is a JSON array (see ``EmbeddingVector``).
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        sa.UniqueConstraint(
            "document_version_id", "ordinal", name="uq_document_chunks_version_ordinal"
        ),
        sa.Index("ix_document_chunks_document_id", "document_id"),
        sa.Index("ix_document_chunks_workspace_id", "workspace_id"),
    )

    document_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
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
    ordinal: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    content: Mapped[str] = mapped_column(sa.Text, nullable=False)
    token_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    char_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    page_number: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(DEFAULT_EMBEDDING_DIMENSIONS), nullable=True
    )
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        sa.JSON, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    # Phase 3 additions
    chunk_id: Mapped[str | None] = mapped_column(sa.String(128), nullable=True)
    parent_chunk_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("document_chunks.id", ondelete="SET NULL"),
        nullable=True,
    )
    block_type: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    section_heading: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    source_location: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    checksum: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    is_parent: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    language: Mapped[str | None] = mapped_column(sa.String(16), nullable=True)
    version_number: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)


DOCUMENT_TABLES: tuple[str, ...] = (
    Document.__tablename__,
    DocumentVersion.__tablename__,
    DocumentChunk.__tablename__,
)

__all__ = ["DOCUMENT_TABLES", "Document", "DocumentChunk", "DocumentVersion"]
