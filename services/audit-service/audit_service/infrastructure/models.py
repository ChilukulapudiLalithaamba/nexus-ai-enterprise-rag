"""Audit service model: append-only security and activity events."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from nexus_common.time import utcnow
from sqlalchemy.orm import Mapped, mapped_column


class AuditEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        sa.Index("ix_audit_events_organization_created", "organization_id", "created_at"),
        sa.Index("ix_audit_events_action", "action"),
        sa.Index("ix_audit_events_actor_id", "actor_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_email: Mapped[str | None] = mapped_column(sa.String(320), nullable=True)
    action: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    resource_type: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(sa.String(120), nullable=True)
    outcome: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="success")
    ip_address: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    created_at: Mapped[Any] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)


AUDIT_TABLES: tuple[str, ...] = (AuditEvent.__tablename__,)

__all__ = ["AUDIT_TABLES", "AuditEvent"]
