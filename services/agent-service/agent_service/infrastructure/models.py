"""Persistence for agent executions, approvals, traces and approval policy."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from sqlalchemy.orm import Mapped, mapped_column


class AgentExecution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_executions"
    __table_args__ = (
        sa.UniqueConstraint("thread_id", name="uq_agent_executions_thread_id"),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_agent_executions_idempotency"
        ),
        sa.Index("ix_agent_executions_org_created", "organization_id", "created_at"),
        sa.Index("ix_agent_executions_workspace", "workspace_id"),
        sa.Index("ix_agent_executions_status", "status"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    conversation_id: Mapped[UUID | None] = mapped_column(sa.Uuid(as_uuid=True), nullable=True)
    thread_id: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(sa.String(120), nullable=True)
    question: Mapped[str] = mapped_column(sa.String(4000), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(24), nullable=False, default="pending")
    mode: Mapped[str | None] = mapped_column(sa.String(16), nullable=True)
    risk_level: Mapped[str] = mapped_column(sa.String(12), nullable=False, default="low")
    action_type: Mapped[str] = mapped_column(sa.String(60), nullable=False, default="research_answer")
    plan: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    result: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(sa.String(1000), nullable=True)
    approval_id: Mapped[UUID | None] = mapped_column(sa.Uuid(as_uuid=True), nullable=True)
    step_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    model_calls: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    retrieval_calls: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class AgentApproval(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_approvals"
    __table_args__ = (
        sa.Index("ix_agent_approvals_org_created", "organization_id", "created_at"),
        sa.Index("ix_agent_approvals_workspace", "workspace_id"),
        sa.Index("ix_agent_approvals_execution", "execution_id"),
        sa.Index("ix_agent_approvals_status", "status"),
    )

    execution_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("agent_executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(sa.String(24), nullable=False, default="pending")
    action_type: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    risk_level: Mapped[str] = mapped_column(sa.String(12), nullable=False)
    reason: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    plan: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    proposed_answer: Mapped[str] = mapped_column(sa.Text, nullable=False, default="")
    citations: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    requested_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    reviewer_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewer_email: Mapped[str | None] = mapped_column(sa.String(320), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(sa.String(1000), nullable=True)


class AgentTraceStep(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "agent_trace_steps"
    __table_args__ = (
        sa.Index("ix_agent_trace_steps_execution", "execution_id", "step"),
        sa.Index("ix_agent_trace_steps_org", "organization_id"),
    )

    execution_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("agent_executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    step: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    node: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    agent: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    status: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="ok")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    duration_ms: Mapped[float] = mapped_column(sa.Float, nullable=False, default=0.0)
    input_summary: Mapped[str] = mapped_column(sa.String(500), nullable=False, default="")
    output_summary: Mapped[str] = mapped_column(sa.String(500), nullable=False, default="")
    retrieval_refs: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False, default=list)
    model: Mapped[str | None] = mapped_column(sa.String(120), nullable=True)
    tokens_estimate: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    retries: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    error_category: Mapped[str | None] = mapped_column(sa.String(60), nullable=True)


class AgentApprovalPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_approval_policies"
    __table_args__ = (
        sa.UniqueConstraint(
            "organization_id", "workspace_id", name="uq_agent_approval_policy_scope"
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    risk_levels: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False, default=list)
    action_types: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False, default=list)
    required_roles: Mapped[list[str]] = mapped_column(sa.JSON, nullable=False, default=list)
    expires_after_minutes: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=1440)


AGENT_TABLES: tuple[str, ...] = (
    AgentExecution.__tablename__,
    AgentApproval.__tablename__,
    AgentTraceStep.__tablename__,
    AgentApprovalPolicy.__tablename__,
)

__all__ = [
    "AGENT_TABLES",
    "AgentApproval",
    "AgentApprovalPolicy",
    "AgentExecution",
    "AgentTraceStep",
]
