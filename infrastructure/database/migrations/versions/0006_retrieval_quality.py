"""Retrieval quality tables (Phase 4, part 3).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-11

Adds two tables:

* ``retrieval_events``: one row per search. Query text is never stored, only a
  fingerprint and its length.
* ``retrieval_feedback``: optional human relevance judgement tied to a chunk,
  a document or a retrieval event.

Both are tenant-scoped and cascade on organization/workspace deletion.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rating_type() -> sa.Enum:
    return sa.Enum(
        "relevant",
        "partially_relevant",
        "not_relevant",
        name="retrieval_rating",
        native_enum=False,
        length=24,
    )


def upgrade() -> None:
    op.create_table(
        "retrieval_events",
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
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("strategy", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ok"),
        sa.Column("error_type", sa.String(64), nullable=True),
        sa.Column("query_fingerprint", sa.String(32), nullable=False),
        sa.Column("query_length", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("dense_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("lexical_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("rerank_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("reranked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_retrieval_events_org_created",
        "retrieval_events",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_retrieval_events_workspace_created",
        "retrieval_events",
        ["workspace_id", "created_at"],
    )
    op.create_index("ix_retrieval_events_strategy", "retrieval_events", ["strategy"])

    op.create_table(
        "retrieval_feedback",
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
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "event_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("retrieval_events.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "chunk_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("document_chunks.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("rating", _rating_type(), nullable=False),
        sa.Column("comment", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_retrieval_feedback_org_created",
        "retrieval_feedback",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_retrieval_feedback_workspace", "retrieval_feedback", ["workspace_id"]
    )
    op.create_index("ix_retrieval_feedback_event", "retrieval_feedback", ["event_id"])


def downgrade() -> None:
    op.drop_table("retrieval_feedback")
    op.drop_table("retrieval_events")

