"""Grounded RAG conversation columns (Phase 5).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-11

* ``conversations.expires_at`` enables the configured conversation lifetime.
* ``messages.evidence`` stores the exact evidence set shown for an answer so a
  citation can be re-verified later without a new retrieval call.

Both columns are nullable or have a server default.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_conversations_expires_at", "conversations", ["expires_at"]
    )

    with op.batch_alter_table("messages") as batch:
        batch.add_column(
            sa.Column("evidence", sa.JSON(), nullable=False, server_default="[]")
        )


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("evidence")
    op.drop_index("ix_conversations_expires_at", table_name="conversations")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("expires_at")
