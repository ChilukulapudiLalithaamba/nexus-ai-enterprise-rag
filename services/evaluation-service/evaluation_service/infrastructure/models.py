"""Evaluation service model: one row per evaluation run."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from nexus_common.enums import EvaluationStatus
from sqlalchemy.orm import Mapped, mapped_column


def _status_type() -> sa.Enum:
    return sa.Enum(
        EvaluationStatus,
        name="evaluation_status",
        native_enum=False,
        length=16,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        sa.Index("ix_evaluation_runs_workspace_id", "workspace_id"),
        sa.Index("ix_evaluation_runs_dataset", "dataset_name"),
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
    dataset_name: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    dataset_version: Mapped[str] = mapped_column(sa.String(32), nullable=False, default="1.0.0")
    status: Mapped[EvaluationStatus] = mapped_column(
        _status_type(), nullable=False, default=EvaluationStatus.PENDING
    )
    top_k: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=5)
    strategy: Mapped[str] = mapped_column(sa.String(24), nullable=False, default="hybrid")
    metrics: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    per_case: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    case_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(sa.String(1000), nullable=True)
    started_at: Mapped[Any | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[Any | None] = mapped_column(UTCDateTime(), nullable=True)


EVALUATION_TABLES: tuple[str, ...] = (EvaluationRun.__tablename__,)

__all__ = ["EVALUATION_TABLES", "EvaluationRun"]
