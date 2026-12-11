"""Retrieval quality tables: one row per search plus optional human feedback.

Neither table stores the query text. A short fingerprint and the query length are
enough to group identical queries without retaining tenant content.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.enums import RetrievalRating
from sqlalchemy.orm import Mapped, mapped_column


def _rating_type() -> sa.Enum:
    return sa.Enum(
        RetrievalRating,
        name="retrieval_rating",
        native_enum=False,
        length=24,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class RetrievalEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One executed search. Tenant-scoped and free of query content."""

    __tablename__ = "retrieval_events"
    __table_args__ = (
        sa.Index("ix_retrieval_events_org_created", "organization_id", "created_at"),
        sa.Index("ix_retrieval_events_workspace_created", "workspace_id", "created_at"),
        sa.Index("ix_retrieval_events_strategy", "strategy"),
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
    created_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    strategy: Mapped[str] = mapped_column(sa.String(24), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="ok")
    error_type: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    query_fingerprint: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    query_length: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    result_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    candidate_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    latency_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    dense_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    lexical_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    rerank_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    reranked: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    warnings: Mapped[list[Any]] = mapped_column(sa.JSON, nullable=False, default=list)


class RetrievalFeedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Human relevance judgement attached to a chunk, document or event."""

    __tablename__ = "retrieval_feedback"
    __table_args__ = (
        sa.Index("ix_retrieval_feedback_org_created", "organization_id", "created_at"),
        sa.Index("ix_retrieval_feedback_workspace", "workspace_id"),
        sa.Index("ix_retrieval_feedback_event", "event_id"),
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
    created_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("retrieval_events.id", ondelete="SET NULL"),
        nullable=True,
    )
    chunk_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=True,
    )
    document_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
    )
    rating: Mapped[RetrievalRating] = mapped_column(_rating_type(), nullable=False)
    comment: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)


RETRIEVAL_TABLES: tuple[str, ...] = (RetrievalEvent.__tablename__, RetrievalFeedback.__tablename__)

__all__ = ["RETRIEVAL_TABLES", "RetrievalEvent", "RetrievalFeedback"]
