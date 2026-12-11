"""Repository for conversations and messages."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from generation_service.infrastructure.models import Conversation, Message


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, conversation_id: UUID) -> Conversation | None:
        statement = select(Conversation).where(Conversation.id == conversation_id)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def add(self, conversation: Conversation) -> Conversation:
        self.session.add(conversation)
        await self.session.flush()
        return conversation

    async def list_for_user(
        self,
        *,
        organization_id: UUID,
        workspace_id: UUID,
        user_id: UUID | None = None,
        limit: int = 20,
    ) -> list[Conversation]:
        statement = select(Conversation).where(
            Conversation.organization_id == organization_id,
            Conversation.workspace_id == workspace_id,
        )
        if user_id is not None:
            statement = statement.where(Conversation.user_id == user_id)
        statement = statement.order_by(Conversation.updated_at.desc()).limit(limit)
        return list((await self.session.execute(statement)).scalars().all())

    async def touch(self, conversation: Conversation) -> None:
        self.session.add(conversation)
        await self.session.flush()


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, message: Message) -> Message:
        self.session.add(message)
        await self.session.flush()
        return message

    async def list_for_conversation(
        self, conversation_id: UUID, *, limit: int | None = None, newest_first: bool = False
    ) -> list[Message]:
        statement = select(Message).where(Message.conversation_id == conversation_id)
        if newest_first:
            statement = statement.order_by(Message.created_at.desc())
        else:
            statement = statement.order_by(Message.created_at.asc())
        if limit is not None:
            statement = statement.limit(limit)
        messages = list((await self.session.execute(statement)).scalars().all())
        return list(reversed(messages)) if newest_first else messages


__all__ = ["ConversationRepository", "MessageRepository"]
