"""Database-backed observability telemetry (traces, spans, metrics, errors, alerts)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from nexus_common.time import utcnow
from sqlalchemy.orm import Mapped, mapped_column


class ObservabilityTrace(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "observability_traces"
    __table_args__ = (
        sa.Index("ix_obs_traces_org_created", "organization_id", "created_at"),
        sa.Index("ix_obs_traces_workspace", "workspace_id"),
        sa.Index("ix_obs_traces_trace_id", "trace_id"),
        sa.Index("ix_obs_traces_request_id", "request_id"),
        sa.Index("ix_obs_traces_status", "status"),
    )

    trace_id: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    request_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    organization_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    service: Mapped[str] = mapped_column(sa.String(80), nullable=False, default="nexus-api-gateway")
    operation: Mapped[str] = mapped_column(sa.String(120), nullable=False, default="http_request")
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="ok")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    duration_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    error_category: Mapped[str | None] = mapped_column(sa.String(60), nullable=True)
    error_message: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)
    extra: Mapped[dict[str, Any]] = mapped_column("metadata", sa.JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)


class ObservabilitySpan(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "observability_spans"
    __table_args__ = (
        sa.Index("ix_obs_spans_trace", "trace_id"),
        sa.Index("ix_obs_spans_name", "name"),
    )

    trace_id: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    span_id: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    parent_span_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    operation: Mapped[str] = mapped_column(sa.String(120), nullable=False, default="")
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="ok")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    duration_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    attributes: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    error_type: Mapped[str | None] = mapped_column(sa.String(120), nullable=True)


class ObservabilityMetricEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "observability_metric_events"
    __table_args__ = (
        sa.Index("ix_obs_metrics_name_created", "name", "created_at"),
        sa.Index("ix_obs_metrics_org", "organization_id"),
    )

    name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    value: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    labels: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    organization_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)


class ObservabilityError(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "observability_errors"
    __table_args__ = (
        sa.Index("ix_obs_errors_org_created", "organization_id", "created_at"),
        sa.Index("ix_obs_errors_category", "category"),
    )

    error_id: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    category: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    message: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    retryable: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    trace_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    organization_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    context: Mapped[dict[str, Any]] = mapped_column(sa.JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)


class ObservabilityAlert(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "observability_alerts"
    __table_args__ = (
        sa.Index("ix_obs_alerts_org_created", "organization_id", "created_at"),
        sa.Index("ix_obs_alerts_status", "status"),
    )

    alert_id: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    rule: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    severity: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    message: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="active")
    fingerprint: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    organization_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    extra: Mapped[dict[str, Any]] = mapped_column("metadata", sa.JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


OBSERVABILITY_TABLES: tuple[str, ...] = (
    ObservabilityTrace.__tablename__,
    ObservabilitySpan.__tablename__,
    ObservabilityMetricEvent.__tablename__,
    ObservabilityError.__tablename__,
    ObservabilityAlert.__tablename__,
)

__all__ = [
    "OBSERVABILITY_TABLES",
    "ObservabilityAlert",
    "ObservabilityError",
    "ObservabilityMetricEvent",
    "ObservabilitySpan",
    "ObservabilityTrace",
]
