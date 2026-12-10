"""Generation service: grounded RAG answers with citations.

Flow: conversation → history → rewrite → retrieve → assemble context → prompt →
LLM → citations → validation → persist → audit. When the workspace has no
matching evidence the service says so instead of guessing.
"""

from __future__ import annotations

import time
from uuid import UUID

from ai_orchestrator.application.citations import build_citations
from ai_orchestrator.application.context import AssembledContext, ContextAssembler
from ai_orchestrator.application.prompts import (
    INSUFFICIENT_CONTEXT_MESSAGE,
    NO_SOURCES_MESSAGE,
    build_messages,
)
from ai_orchestrator.application.query import QueryRewriter, build_rewriter
from ai_orchestrator.application.validation import AnswerValidator
from nexus_ai_core.providers.base import ChatMessage, LLMProvider
from nexus_ai_core.providers.extractive import INSUFFICIENT_CONTEXT
from nexus_ai_core.tokens import count_tokens
from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import MessageRole, Permission
from nexus_common.exceptions import ConflictError, NotFoundError
from nexus_common.text import snippet
from nexus_common.time import utcnow
from nexus_contracts.chat import (
    ChatAnswer,
    ChatQueryRequest,
    ConversationDetail,
    ConversationRead,
    MessageRead,
)
from nexus_contracts.retrieval import RetrievedChunk
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext
from retrieval_service.application.interfaces import SearchHit
from retrieval_service.application.service import RetrievalService

from generation_service.infrastructure.models import Conversation, Message
from generation_service.infrastructure.repositories import (
    ConversationRepository,
    MessageRepository,
)

logger = get_logger(__name__)

MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CHARS = 800


def _to_search_hit(chunk: RetrievedChunk) -> SearchHit:
    return SearchHit(
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        document_title=chunk.document_title,
        content=chunk.content,
        ordinal=chunk.ordinal,
        page_number=chunk.page_number,
        score=chunk.score,
        dense_score=chunk.dense_score,
        sparse_score=chunk.sparse_score,
        rerank_score=chunk.rerank_score,
        metadata=chunk.metadata,
    )


class GenerationService:
    def __init__(
        self,
        database: Database,
        retrieval: RetrievalService,
        llm: LLMProvider,
        *,
        assembler: ContextAssembler | None = None,
        validator: AnswerValidator | None = None,
        rewriter: QueryRewriter | None = None,
        audit: AuditWriter | None = None,
        temperature: float = 0.0,
        max_answer_tokens: int = 512,
    ) -> None:
        self._database = database
        self._retrieval = retrieval
        self._llm = llm
        self._assembler = assembler or ContextAssembler()
        self._validator = validator or AnswerValidator()
        self._rewriter = rewriter or build_rewriter()
        self._audit: AuditWriter = audit or NullAuditWriter()
        self._temperature = temperature
        self._max_answer_tokens = max_answer_tokens

    async def ask(self, tenant: TenantContext, request: ChatQueryRequest) -> ChatAnswer:
        tenant.require(Permission.CHAT_EXECUTE)
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before asking questions.", code="workspace_required"
            )

        conversation, history = await self._prepare_conversation(tenant, request)
        started = time.perf_counter()

        rewritten = await self._rewriter.rewrite(
            request.question, history=[message.content for message in history]
        )
        search = await self._retrieval.search(
            tenant,
            query=rewritten,
            top_k=request.top_k,
            strategy=request.strategy,
        )
        context = self._assembler.assemble(
            [_to_search_hit(chunk) for chunk in search.results]
        )

        if context.is_empty:
            return await self._persist_and_return(
                tenant,
                conversation=conversation,
                request=request,
                answer_text=NO_SOURCES_MESSAGE,
                context=context,
                citations=[],
                grounded=False,
                insufficient=True,
                confidence=0.0,
                model=self._llm.model,
                provider=self._llm.name,
                usage={},
                started=started,
            )

        history_messages: list[ChatMessage] = []
        for message in history:
            if message.role is MessageRole.USER:
                history_messages.append(
                    ChatMessage(role="user", content=message.content[:MAX_HISTORY_CHARS])
                )
            elif message.role is MessageRole.ASSISTANT:
                history_messages.append(
                    ChatMessage(role="assistant", content=message.content[:MAX_HISTORY_CHARS])
                )

        messages = build_messages(
            question=rewritten,
            context_block=context.render(),
            history=history_messages,
        )
        response = await self._llm.complete(
            messages,
            temperature=self._temperature,
            max_tokens=self._max_answer_tokens,
        )

        text = (response.text or "").strip()
        if INSUFFICIENT_CONTEXT in text:
            return await self._persist_and_return(
                tenant,
                conversation=conversation,
                request=request,
                answer_text=INSUFFICIENT_CONTEXT_MESSAGE,
                context=context,
                citations=[],
                grounded=False,
                insufficient=True,
                confidence=0.0,
                model=response.model,
                provider=response.provider,
                usage=response.usage.as_dict(),
                started=started,
            )

        citations = build_citations(text, context)
        assessment = self._validator.assess(answer=text, context=context, citations=citations)

        return await self._persist_and_return(
            tenant,
            conversation=conversation,
            request=request,
            answer_text=text,
            context=context,
            citations=citations,
            grounded=assessment.grounded,
            insufficient=False,
            confidence=assessment.confidence,
            model=response.model,
            provider=response.provider,
            usage=response.usage.as_dict(),
            started=started,
            issues=assessment.issues,
        )

    async def _prepare_conversation(
        self, tenant: TenantContext, request: ChatQueryRequest
    ) -> tuple[Conversation, list[Message]]:
        async with self._database.read_only() as session:
            conversations = ConversationRepository(session)
            messages = MessageRepository(session)
            if request.conversation_id is not None:
                conversation = await conversations.get(request.conversation_id)
                if (
                    conversation is None
                    or conversation.organization_id != tenant.organization_id
                ):
                    raise NotFoundError("Conversation not found.")
                tenant.assert_workspace_access(conversation.workspace_id)
                history = (
                    await messages.list_for_conversation(
                        conversation.id, limit=MAX_HISTORY_MESSAGES, newest_first=True
                    )
                    if request.use_history
                    else []
                )
                return conversation, history

        async with self._database.transaction() as session:
            conversation = await ConversationRepository(session).add(
                Conversation(
                    organization_id=tenant.organization_id,
                    workspace_id=tenant.workspace_id,
                    user_id=tenant.user_id,
                    title=snippet(request.question, length=80),
                )
            )
        return conversation, []

    async def _persist_and_return(
        self,
        tenant: TenantContext,
        *,
        conversation: Conversation,
        request: ChatQueryRequest,
        answer_text: str,
        context: AssembledContext,
        citations: list,
        grounded: bool,
        insufficient: bool,
        confidence: float,
        model: str,
        provider: str,
        usage: dict[str, int],
        started: float,
        issues: list[str] | None = None,
    ) -> ChatAnswer:
        latency = round((time.perf_counter() - started) * 1000, 2)
        now = utcnow()
        async with self._database.transaction() as session:
            messages = MessageRepository(session)
            await messages.add(
                Message(
                    conversation_id=conversation.id,
                    role=MessageRole.USER,
                    content=request.question,
                    citations=[],
                    token_count=count_tokens(request.question),
                    created_at=now,
                )
            )
            assistant = await messages.add(
                Message(
                    conversation_id=conversation.id,
                    role=MessageRole.ASSISTANT,
                    content=answer_text,
                    citations=[citation.model_dump(mode="json") for citation in citations],
                    model=model,
                    provider=provider,
                    confidence=confidence,
                    latency_ms=latency,
                    token_count=count_tokens(answer_text),
                    created_at=now,
                )
            )
            stored_conversation = await ConversationRepository(session).get(conversation.id)
            if stored_conversation is not None:
                stored_conversation.updated_at = now
            await self._audit.write(
                action="chat.answered",
                resource_type="conversation",
                resource_id=str(conversation.id),
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={
                    "grounded": grounded,
                    "citations": len(citations),
                    "context_chunks": len(context.items),
                    "confidence": confidence,
                    "provider": provider,
                    "issues": issues or [],
                },
            )

        if issues:
            logger.info(
                "answer validation issues",
                extra={"conversation_id": str(conversation.id), "issues": issues},
            )
        return ChatAnswer(
            conversation_id=conversation.id,
            message_id=assistant.id,
            answer=answer_text,
            grounded=grounded,
            insufficient_context=insufficient,
            citations=citations,
            confidence=confidence,
            model=model,
            provider=provider,
            latency_ms=latency,
            usage=usage,
            context_chunks=len(context.items),
        )

    async def list_conversations(self, tenant: TenantContext) -> list[ConversationRead]:
        tenant.require(Permission.CHAT_READ)
        if tenant.workspace_id is None:
            return []
        async with self._database.read_only() as session:
            conversations = await ConversationRepository(session).list_for_user(
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
            )
            return [
                ConversationRead(
                    id=conversation.id,
                    workspace_id=conversation.workspace_id,
                    title=conversation.title,
                    created_at=conversation.created_at,
                    updated_at=conversation.updated_at,
                )
                for conversation in conversations
            ]

    async def get_conversation(
        self, tenant: TenantContext, conversation_id: UUID
    ) -> ConversationDetail:
        tenant.require(Permission.CHAT_READ)
        async with self._database.read_only() as session:
            conversation = await ConversationRepository(session).get(conversation_id)
            if conversation is None or conversation.organization_id != tenant.organization_id:
                raise NotFoundError("Conversation not found.")
            tenant.assert_workspace_access(conversation.workspace_id)
            messages = await MessageRepository(session).list_for_conversation(conversation.id)
            return ConversationDetail(
                conversation=ConversationRead(
                    id=conversation.id,
                    workspace_id=conversation.workspace_id,
                    title=conversation.title,
                    created_at=conversation.created_at,
                    updated_at=conversation.updated_at,
                ),
                messages=[
                    MessageRead(
                        id=message.id,
                        conversation_id=message.conversation_id,
                        role=message.role,
                        content=message.content,
                        citations=message.citations or [],
                        created_at=message.created_at,
                    )
                    for message in messages
                ],
            )


__all__ = ["GenerationService"]
