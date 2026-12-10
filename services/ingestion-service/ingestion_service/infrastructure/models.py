"""Ingestion service model: one job per document version (idempotency key)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from nexus_common.enums import IngestionState
from sqlalchemy.orm import Mapped, mapped_column


def _state_type() -> sa.Enum:
    return sa.Enum(
        IngestionState,
        name="ingestion_state",
        native_enum=False,
        length=16,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class IngestionJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        sa.UniqueConstraint("document_version_id", name="uq_ingestion_jobs_document_version"),
        sa.Index("ix_ingestion_jobs_document_id", "document_id"),
        sa.Index("ix_ingestion_jobs_state", "state"),
        sa.Index("ix_ingestion_jobs_workspace_id", "workspace_id"),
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
    document_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    document_version_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    requested_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    state: Mapped[IngestionState] = mapped_column(
        _state_type(), nullable=False, default=IngestionState.PENDING
    )
    attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=3)
    error_message: Mapped[str | None] = mapped_column(sa.String(1000), nullable=True)
    stats: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


INGESTION_TABLES: tuple[str, ...] = (IngestionJob.__tablename__,)

__all__ = ["INGESTION_TABLES", "IngestionJob"]
