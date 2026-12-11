"""Multi-agent executions, approvals, traces and approval policy (Phase 5.2).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-11

Also grants the new agent permissions to the built-in roles. Existing
deployments already have the RBAC catalog, so the grants must be added here;
fresh ``create_all`` databases get them from the Python seeder.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_PERMISSIONS = ("agent:run", "agent:read", "approval:decide")
GRANTS = {
    "super_admin": NEW_PERMISSIONS,
    "org_admin": NEW_PERMISSIONS,
    "workspace_admin": NEW_PERMISSIONS,
    "member": ("agent:run", "agent:read"),
    "viewer": ("agent:read",),
}


def _ts() -> datetime:
    return datetime.now(timezone.utc)


def upgrade() -> None:
    op.create_table(
        "agent_executions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("thread_id", sa.String(64), nullable=False, unique=True),
        sa.Column("idempotency_key", sa.String(120), nullable=True),
        sa.Column("question", sa.String(4000), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("mode", sa.String(16), nullable=True),
        sa.Column("risk_level", sa.String(12), nullable=False, server_default="low"),
        sa.Column(
            "action_type", sa.String(60), nullable=False, server_default="research_answer"
        ),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.String(1000), nullable=True),
        sa.Column("approval_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("step_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("model_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retrieval_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_agent_executions_idempotency"
        ),
    )
    op.create_index(
        "ix_agent_executions_org_created", "agent_executions", ["organization_id", "created_at"]
    )
    op.create_index("ix_agent_executions_workspace", "agent_executions", ["workspace_id"])
    op.create_index("ix_agent_executions_status", "agent_executions", ["status"])

    op.create_table(
        "agent_approvals",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "execution_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("agent_executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("action_type", sa.String(60), nullable=False),
        sa.Column("risk_level", sa.String(12), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("proposed_answer", sa.Text(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column(
            "requested_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reviewer_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewer_email", sa.String(320), nullable=True),
        sa.Column("decision_note", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_agent_approvals_org_created", "agent_approvals", ["organization_id", "created_at"]
    )
    op.create_index("ix_agent_approvals_workspace", "agent_approvals", ["workspace_id"])
    op.create_index("ix_agent_approvals_execution", "agent_approvals", ["execution_id"])
    op.create_index("ix_agent_approvals_status", "agent_approvals", ["status"])

    op.create_table(
        "agent_trace_steps",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "execution_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("agent_executions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column("node", sa.String(60), nullable=False),
        sa.Column("agent", sa.String(60), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ok"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("input_summary", sa.String(500), nullable=False, server_default=""),
        sa.Column("output_summary", sa.String(500), nullable=False, server_default=""),
        sa.Column("retrieval_refs", sa.JSON(), nullable=False),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("tokens_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_category", sa.String(60), nullable=True),
    )
    op.create_index(
        "ix_agent_trace_steps_execution", "agent_trace_steps", ["execution_id", "step"]
    )
    op.create_index("ix_agent_trace_steps_org", "agent_trace_steps", ["organization_id"])

    op.create_table(
        "agent_approval_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("risk_levels", sa.JSON(), nullable=False),
        sa.Column("action_types", sa.JSON(), nullable=False),
        sa.Column("required_roles", sa.JSON(), nullable=False),
        sa.Column(
            "expires_after_minutes", sa.Integer(), nullable=False, server_default="1440"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "workspace_id", name="uq_agent_approval_policy_scope"
        ),
    )

    # ---------------------------------------------------------- RBAC backfill
    metadata = sa.MetaData()
    permissions = sa.Table("permissions", metadata, autoload_with=op.get_bind())
    roles = sa.Table("roles", metadata, autoload_with=op.get_bind())
    role_permissions = sa.Table("role_permissions", metadata, autoload_with=op.get_bind())
    connection = op.get_bind()

    permission_ids: dict[str, object] = {}
    for name in NEW_PERMISSIONS:
        existing = connection.execute(
            sa.select(permissions.c.id).where(permissions.c.name == name)
        ).scalar()
        if existing is None:
            permission_id = uuid4()
            connection.execute(
                permissions.insert().values(
                    id=permission_id,
                    name=name,
                    description=None,
                    created_at=_ts(),
                    updated_at=_ts(),
                )
            )
            permission_ids[name] = permission_id
        else:
            permission_ids[name] = existing

    for role_name, names in GRANTS.items():
        role_id = connection.execute(
            sa.select(roles.c.id).where(roles.c.name == role_name)
        ).scalar()
        if role_id is None:
            continue
        for name in names:
            grant_exists = connection.execute(
                sa.select(role_permissions.c.id).where(
                    role_permissions.c.role_id == role_id,
                    role_permissions.c.permission_id == permission_ids[name],
                )
            ).scalar()
            if grant_exists is None:
                connection.execute(
                    role_permissions.insert().values(
                        id=uuid4(),
                        role_id=role_id,
                        permission_id=permission_ids[name],
                    )
                )


def downgrade() -> None:
    metadata = sa.MetaData()
    permissions = sa.Table("permissions", metadata, autoload_with=op.get_bind())
    role_permissions = sa.Table("role_permissions", metadata, autoload_with=op.get_bind())
    connection = op.get_bind()
    ids = [
        row[0]
        for row in connection.execute(
            sa.select(permissions.c.id).where(permissions.c.name.in_(NEW_PERMISSIONS))
        )
    ]
    if ids:
        connection.execute(
            role_permissions.delete().where(role_permissions.c.permission_id.in_(ids))
        )
        connection.execute(permissions.delete().where(permissions.c.id.in_(ids)))
    op.drop_table("agent_approval_policies")
    op.drop_table("agent_trace_steps")
    op.drop_table("agent_approvals")
    op.drop_table("agent_executions")
