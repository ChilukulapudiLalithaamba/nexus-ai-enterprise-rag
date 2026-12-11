"""Generation service models: conversations and messages.

Table ownership: generation service. Assistant messages store the citations that
were shown to the user, so an answer can always be audited against its sources.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from nexus_common.enums import MessageRole
from sqlalchemy.orm import Mapped, mapped_column


def _role_type() -> sa.Enum:
    return sa.Enum(
        MessageRole,
        name="message_role",
        native_enum=False,
        length=16,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        sa.Index("ix_conversations_workspace_id", "workspace_id"),
        sa.Index("ix_conversations_user_id", "user_id"),
        sa.Index("ix_conversations_expires_at", "expires_at"),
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
    user_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(sa.String(200), nullable=False)
    expires_at: Mapped[Any | None] = mapped_column(UTCDateTime(), nullable=True)


class Message(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        sa.Index("ix_messages_conversation_id", "conversation_id"),
        sa.Index("ix_messages_created_at", "created_at"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[MessageRole] = mapped_column(_role_type(), nullable=False)
    content: Mapped[str] = mapped_column(sa.Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        sa.JSON, nullable=False, default=list
    )
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(sa.JSON, nullable=False, default=list)
    model: Mapped[str | None] = mapped_column(sa.String(120), nullable=True)
    provider: Mapped[str | None] = mapped_column(sa.String(60), nullable=True)
    confidence: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(sa.Float, nullable=True)
    token_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    created_at: Mapped[Any] = mapped_column(UTCDateTime(), nullable=False)


GENERATION_TABLES: tuple[str, ...] = (Conversation.__tablename__, Message.__tablename__)

__all__ = ["GENERATION_TABLES", "Conversation", "Message"]
