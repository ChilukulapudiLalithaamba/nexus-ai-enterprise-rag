"""Grounded RAG engine: conversation → retrieval → evidence → answer → verify.

The service never invents an answer. When retrieval finds nothing, when the
model says the context is insufficient, or when citation verification fails, the
response says so and reports why.
"""

from __future__ import annotations

import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Literal
from uuid import UUID

from ai_orchestrator.application.citations import (
    build_citations,
    build_evidence,
    quote_is_verbatim,
)
from ai_orchestrator.application.context import AssembledContext, ContextAssembler
from ai_orchestrator.application.prompts import (
    INSUFFICIENT_CONTEXT_MESSAGE,
    NO_SOURCES_MESSAGE,
    build_messages,
)
from ai_orchestrator.application.query import QueryRewriter, build_rewriter
from ai_orchestrator.application.validation import AnswerAssessment, AnswerValidator
from ai_orchestrator.application.verification import VerificationResult, verify_answer
from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion
from nexus_ai_core.exceptions import (
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_ai_core.providers.base import ChatMessage, LLMProvider, LLMResponse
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
    ConversationCreate,
    ConversationDetail,
    ConversationRead,
    ConversationRename,
    EvidenceRead,
    LatencyInformation,
    MessageRead,
    ModelInformation,
    RetrievalSummary,
    VerificationStatus,
    VerifyResponse,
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

DEFAULT_TITLE = "New conversation"
_INJECTION = re.compile(
    r"(ignore (all )?(previous|prior|above) instructions|system prompt|you are now|"
    r"reveal (the )?(prompt|secret|password)|disregard (the )?(rules|instructions))",
    re.IGNORECASE,
)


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
        rrf_score=chunk.rrf_score,
        rerank_score=chunk.rerank_score,
        metadata=chunk.metadata,
        document_version=chunk.document_version,
        parent_chunk_id=chunk.parent_chunk_id,
        parent_content=chunk.parent_content,
        section_heading=chunk.section_heading,
        retrieval_method=chunk.retrieval_method,
        uploaded_at=chunk.uploaded_at,
        version_created_at=chunk.version_created_at,
        file_modified_at=chunk.file_modified_at,
    )


@dataclass
class _Prepared:
    conversation: Conversation
    history: list[Message]
    context: AssembledContext
    evidence: list[EvidenceRead]
    rewritten: str
    retrieval: Any
    retrieval_ms: float
    context_ms: float
    warnings: list[str]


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
        history_messages: int = 6,
        history_chars: int = 800,
        conversation_ttl_days: int = 30,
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
        self._history_messages = max(0, history_messages)
        self._history_chars = max(0, history_chars)
        self._conversation_ttl_days = max(0, conversation_ttl_days)

    # -------------------------------------------------------------------- ask
    async def ask(self, tenant: TenantContext, request: ChatQueryRequest) -> ChatAnswer:
        tenant.require(Permission.CHAT_EXECUTE)
        started = time.perf_counter()
        prepared = await self._prepare(tenant, request)

        if prepared.context.is_empty:
            return await self._persist_and_return(
                tenant,
                request=request,
                prepared=prepared,
                answer_text=NO_SOURCES_MESSAGE,
                citations=[],
                assessment=AnswerAssessment(False, 0.0, True, ["no_evidence"]),
                verification=VerificationResult("unverified", ["no_evidence"], 0, 0),
                grounding_status="no_evidence",
                response=None,
                generation_ms=0.0,
                validation_ms=0.0,
                started=started,
            )

        messages = self._messages(prepared)
        try:
            response = await self._llm.complete(
                messages,
                temperature=self._temperature,
                max_tokens=self._max_answer_tokens,
            )
        except (ProviderUnavailableError, ProviderTimeoutError, ModelNotFoundError) as exc:
            logger.warning(
                "generation provider failed",
                extra={"provider": self._llm.name, "error_code": exc.code},
            )
            return await self._persist_and_return(
                tenant,
                request=request,
                prepared=prepared,
                answer_text=(
                    "The language model is not available, so no answer was generated. "
                    "Start Ollama and pull the configured model, or set LLM_PROVIDER=extractive."
                ),
                citations=[],
                assessment=AnswerAssessment(False, 0.0, True, ["provider_unavailable"]),
                verification=VerificationResult("unverified", ["provider_unavailable"], 0, 0),
                grounding_status="not_verified",
                response=None,
                generation_ms=0.0,
                validation_ms=0.0,
                started=started,
                extra_warnings=[f"provider_unavailable:{exc.code}"],
            )

        text = (response.text or "").strip()
        if INSUFFICIENT_CONTEXT in text and len(text) <= len(INSUFFICIENT_CONTEXT) + 40:
            return await self._persist_and_return(
                tenant,
                request=request,
                prepared=prepared,
                answer_text=INSUFFICIENT_CONTEXT_MESSAGE,
                citations=[],
                assessment=AnswerAssessment(
                    False, 0.0, True, ["insufficient_context"]
                ),
                verification=VerificationResult(
                    "unverified", ["insufficient_context"], 0, 0
                ),
                grounding_status="insufficient_evidence",
                response=response,
                generation_ms=response.latency_ms,
                validation_ms=0.0,
                started=started,
            )

        validation_started = time.perf_counter()
        citations = build_citations(text, prepared.context)
        assessment = self._validator.assess(
            answer=text, context=prepared.context, citations=citations
        )
        verification = verify_answer(
            answer=text, citations=citations, context=prepared.context
        )
        db_issues = await self._verify_against_database(tenant, citations, prepared.context)
        if db_issues:
            verification = VerificationResult(
                "needs_revision",
                [*verification.issues, *db_issues],
                verification.checked,
                max(0, verification.valid - len(db_issues)),
            )
        validation_ms = round((time.perf_counter() - validation_started) * 1000, 2)

        grounded = assessment.grounded and verification.status == "verified"
        return await self._persist_and_return(
            tenant,
            request=request,
            prepared=prepared,
            answer_text=text,
            citations=citations,
            assessment=assessment,
            verification=verification,
            grounding_status="grounded" if grounded else "not_verified",
            response=response,
            generation_ms=response.latency_ms,
            validation_ms=validation_ms,
            started=started,
            extra_warnings=(
                [] if verification.status == "verified" else ["answer_needs_revision"]
            ),
        )

    # ----------------------------------------------------------------- stream
    async def stream(
        self, tenant: TenantContext, request: ChatQueryRequest
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield SSE-friendly events: retrieval, token, done or error."""
        tenant.require(Permission.CHAT_EXECUTE)
        started = time.perf_counter()
        try:
            prepared = await self._prepare(tenant, request)
        except (ConflictError, NotFoundError) as exc:
            yield {"event": "error", "data": {"code": exc.code, "message": exc.message}}
            return

        yield {
            "event": "retrieval",
            "data": {
                "conversation_id": str(prepared.conversation.id),
                "summary": self._retrieval_summary(prepared, top_k=request.top_k).model_dump(),
                "evidence": [item.model_dump(mode="json") for item in prepared.evidence],
            },
        }

        if prepared.context.is_empty:
            answer = await self._persist_and_return(
                tenant,
                request=request,
                prepared=prepared,
                answer_text=NO_SOURCES_MESSAGE,
                citations=[],
                assessment=AnswerAssessment(False, 0.0, True, ["no_evidence"]),
                verification=VerificationResult("unverified", ["no_evidence"], 0, 0),
                grounding_status="no_evidence",
                response=None,
                generation_ms=0.0,
                validation_ms=0.0,
                started=started,
            )
            yield {"event": "token", "data": {"text": answer.answer}}
            yield {"event": "done", "data": answer.model_dump(mode="json")}
            return

        messages = self._messages(prepared)
        pieces: list[str] = []
        try:
            async for piece in self._llm.astream(
                messages,
                temperature=self._temperature,
                max_tokens=self._max_answer_tokens,
            ):
                pieces.append(piece)
                yield {"event": "token", "data": {"text": piece}}
        except (ProviderUnavailableError, ProviderTimeoutError, ModelNotFoundError) as exc:
            yield {
                "event": "error",
                "data": {
                    "code": exc.code,
                    "message": (
                        "The language model is not available. Start Ollama and pull the "
                        "configured model, or use the extractive provider."
                    ),
                },
            }
            return

        text = "".join(pieces).strip()
        generation_ms = round((time.perf_counter() - started) * 1000, 2)
        if INSUFFICIENT_CONTEXT in text and len(text) <= len(INSUFFICIENT_CONTEXT) + 40:
            answer = await self._persist_and_return(
                tenant,
                request=request,
                prepared=prepared,
                answer_text=INSUFFICIENT_CONTEXT_MESSAGE,
                citations=[],
                assessment=AnswerAssessment(False, 0.0, True, ["insufficient_context"]),
                verification=VerificationResult(
                    "unverified", ["insufficient_context"], 0, 0
                ),
                grounding_status="insufficient_evidence",
                response=None,
                generation_ms=generation_ms,
                validation_ms=0.0,
                started=started,
            )
            yield {"event": "done", "data": answer.model_dump(mode="json")}
            return

        validation_started = time.perf_counter()
        citations = build_citations(text, prepared.context)
        assessment = self._validator.assess(
            answer=text, context=prepared.context, citations=citations
        )
        verification = verify_answer(
            answer=text, citations=citations, context=prepared.context
        )
        db_issues = await self._verify_against_database(tenant, citations, prepared.context)
        if db_issues:
            verification = VerificationResult(
                "needs_revision",
                [*verification.issues, *db_issues],
                verification.checked,
                max(0, verification.valid - len(db_issues)),
            )
        validation_ms = round((time.perf_counter() - validation_started) * 1000, 2)
        answer = await self._persist_and_return(
            tenant,
            request=request,
            prepared=prepared,
            answer_text=text,
            citations=citations,
            assessment=assessment,
            verification=verification,
            grounding_status=(
                "grounded"
                if assessment.grounded and verification.status == "verified"
                else "not_verified"
            ),
            response=None,
            generation_ms=generation_ms,
            validation_ms=validation_ms,
            started=started,
            extra_warnings=(
                [] if verification.status == "verified" else ["answer_needs_revision"]
            ),
        )
        yield {"event": "done", "data": answer.model_dump(mode="json")}

    # ----------------------------------------------------------------- verify
    async def verify_message(self, tenant: TenantContext, message_id: UUID) -> VerifyResponse:
        tenant.require(Permission.CHAT_READ)
        async with self._database.read_only() as session:
            message = await session.get(Message, message_id)
            if message is None:
                raise NotFoundError("Message not found.")
            conversation = await session.get(Conversation, message.conversation_id)
            if conversation is None or conversation.organization_id != tenant.organization_id:
                raise NotFoundError("Message not found.")
            tenant.assert_workspace_access(conversation.workspace_id)
            if conversation.user_id != tenant.user_id:
                raise NotFoundError("Message not found.")
            stored = message.citations or []

        issues: list[str] = []
        valid = 0
        for item in stored:
            problems = await self._verify_citation_payload(tenant, item)
            if problems:
                issues.extend(problems)
            else:
                valid += 1
        checked = len(stored)
        unique = list(dict.fromkeys(issues))
        status: VerificationStatus
        if checked == 0:
            status = "unverified"
        elif unique or valid != checked:
            status = "needs_revision"
        else:
            status = "verified"
        return VerifyResponse(
            message_id=message.id,
            conversation_id=message.conversation_id,
            status=status,
            citations_checked=checked,
            citations_valid=valid,
            evidence_count=len({item.get("evidence_id") for item in stored}),
            issues=unique,
            checked_at=utcnow(),
        )

    # ---------------------------------------------------------- conversations
    async def create_conversation(
        self, tenant: TenantContext, payload: ConversationCreate | None = None
    ) -> ConversationRead:
        tenant.require(Permission.CHAT_EXECUTE)
        workspace_id = self._workspace(tenant)
        title = (payload.title if payload and payload.title else DEFAULT_TITLE).strip()
        conversation = await self._new_conversation(tenant, workspace_id, title)
        return self._read_conversation(conversation)

    async def list_conversations(self, tenant: TenantContext) -> list[ConversationRead]:
        tenant.require(Permission.CHAT_READ)
        if tenant.workspace_id is None:
            return []
        async with self._database.read_only() as session:
            conversations = await ConversationRepository(session).list_for_user(
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                user_id=tenant.user_id,
            )
        return [
            self._read_conversation(conversation)
            for conversation in conversations
            if not self._is_expired(conversation)
        ]

    async def get_conversation(
        self, tenant: TenantContext, conversation_id: UUID
    ) -> ConversationDetail:
        tenant.require(Permission.CHAT_READ)
        conversation = await self._owned_conversation(tenant, conversation_id)
        async with self._database.read_only() as session:
            messages = await MessageRepository(session).list_for_conversation(conversation.id)
        return ConversationDetail(
            conversation=self._read_conversation(conversation),
            messages=[self._read_message(message) for message in messages],
        )

    async def list_messages(
        self, tenant: TenantContext, conversation_id: UUID
    ) -> list[MessageRead]:
        tenant.require(Permission.CHAT_READ)
        conversation = await self._owned_conversation(tenant, conversation_id)
        async with self._database.read_only() as session:
            messages = await MessageRepository(session).list_for_conversation(conversation.id)
        return [self._read_message(message) for message in messages]

    async def rename_conversation(
        self, tenant: TenantContext, conversation_id: UUID, payload: ConversationRename
    ) -> ConversationRead:
        tenant.require(Permission.CHAT_EXECUTE)
        conversation = await self._owned_conversation(tenant, conversation_id)
        async with self._database.transaction() as session:
            stored = await session.get(Conversation, conversation.id)
            if stored is None:
                raise NotFoundError("Conversation not found.")
            stored.title = payload.title.strip()
            stored.updated_at = utcnow()
        conversation.title = payload.title.strip()
        return self._read_conversation(conversation)

    async def delete_conversation(self, tenant: TenantContext, conversation_id: UUID) -> None:
        tenant.require(Permission.CHAT_EXECUTE)
        conversation = await self._owned_conversation(tenant, conversation_id)
        async with self._database.transaction() as session:
            stored = await session.get(Conversation, conversation.id)
            if stored is not None:
                await session.delete(stored)
        await self._audit.write(
            action="chat.conversation_deleted",
            resource_type="conversation",
            resource_id=str(conversation_id),
            organization_id=tenant.organization_id,
            workspace_id=conversation.workspace_id,
            actor_id=tenant.user_id,
            actor_email=tenant.email,
            detail={},
        )

    # ----------------------------------------------------------------- helpers
    async def _prepare(self, tenant: TenantContext, request: ChatQueryRequest) -> _Prepared:
        workspace_id = self._workspace(tenant)
        conversation, history = await self._prepare_conversation(tenant, request, workspace_id)
        started = time.perf_counter()
        rewritten = await self._rewriter.rewrite(
            request.question,
            history=[message.content for message in history],
        )
        search = await self._retrieval.search(
            tenant,
            query=rewritten,
            top_k=request.top_k,
            strategy=request.strategy,
            rerank=request.rerank,
            expand_parents=request.expand_parents,
        )
        retrieval_ms = round((time.perf_counter() - started) * 1000, 2)

        context_started = time.perf_counter()
        context = self._assembler.assemble([_to_search_hit(result) for result in search.results])
        context_ms = round((time.perf_counter() - context_started) * 1000, 2)
        evidence = build_evidence(context)
        warnings = list(search.warnings)
        if context.items and any(_INJECTION.search(item.text) for item in context.items):
            warnings.append("prompt_injection_attempt_in_sources")
        if search.results and context.is_empty:
            warnings.append("all_candidates_dropped_by_context_budget")
        return _Prepared(
            conversation=conversation,
            history=history,
            context=context,
            evidence=evidence,
            rewritten=rewritten,
            retrieval=search,
            retrieval_ms=retrieval_ms,
            context_ms=context_ms,
            warnings=warnings,
        )

    def _messages(self, prepared: _Prepared) -> list[ChatMessage]:
        history: list[ChatMessage] = []
        for message in prepared.history[-self._history_messages :] if self._history_messages else []:
            role: Literal["user", "assistant"] = (
                "user" if message.role is MessageRole.USER else "assistant"
            )
            history.append(
                ChatMessage(role=role, content=message.content[: self._history_chars])
            )
        return build_messages(
            question=prepared.rewritten,
            context_block=prepared.context.render(),
            history=history,
        )

    def _retrieval_summary(self, prepared: _Prepared, *, top_k: int) -> RetrievalSummary:
        search = prepared.retrieval
        return RetrievalSummary(
            strategy=search.strategy,
            queries=list(search.queries),
            top_k=top_k,
            candidate_counts=dict(search.candidate_counts),
            selected_results=len(search.results),
            context_items=len(prepared.context.items),
            context_tokens=prepared.context.token_count,
            dropped=prepared.context.dropped,
            truncated=prepared.context.truncated,
            reranked=search.reranked,
        )

    async def _persist_and_return(
        self,
        tenant: TenantContext,
        *,
        request: ChatQueryRequest,
        prepared: _Prepared,
        answer_text: str,
        citations: list,
        assessment: AnswerAssessment,
        verification: VerificationResult,
        grounding_status: str,
        response: LLMResponse | None,
        generation_ms: float,
        validation_ms: float,
        started: float,
        extra_warnings: list[str] | None = None,
    ) -> ChatAnswer:
        total_ms = round((time.perf_counter() - started) * 1000, 2)
        now = utcnow()
        usage = response.usage.as_dict() if response else {}
        model = response.model if response else self._llm.model
        provider = response.provider if response else self._llm.name
        warnings = list(dict.fromkeys([*prepared.warnings, *(extra_warnings or [])]))

        async with self._database.transaction() as session:
            messages = MessageRepository(session)
            await messages.add(
                Message(
                    conversation_id=prepared.conversation.id,
                    role=MessageRole.USER,
                    content=request.question,
                    citations=[],
                    token_count=count_tokens(request.question),
                    created_at=now,
                )
            )
            assistant = await messages.add(
                Message(
                    conversation_id=prepared.conversation.id,
                    role=MessageRole.ASSISTANT,
                    content=answer_text,
                    citations=[citation.model_dump(mode="json") for citation in citations],
                    evidence=[item.model_dump(mode="json") for item in prepared.evidence],
                    model=model,
                    provider=provider,
                    confidence=assessment.confidence,
                    latency_ms=total_ms,
                    token_count=count_tokens(answer_text),
                    created_at=now,
                )
            )
            stored = await ConversationRepository(session).get(prepared.conversation.id)
            if stored is not None:
                stored.updated_at = now
            await self._audit.write(
                action="chat.answered",
                resource_type="conversation",
                resource_id=str(prepared.conversation.id),
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={
                    "grounded": grounding_status == "grounded",
                    "citations": len(citations),
                    "context_chunks": len(prepared.context.items),
                    "verification": verification.status,
                    "provider": provider,
                },
            )

        if verification.issues:
            logger.info(
                "answer verification issues",
                extra={
                    "conversation_id": str(prepared.conversation.id),
                    "issues": verification.issues,
                },
            )
        return ChatAnswer(
            conversation_id=prepared.conversation.id,
            message_id=assistant.id,
            answer=answer_text,
            grounded=grounding_status == "grounded",
            insufficient_context=grounding_status in ("insufficient_evidence", "no_evidence"),
            citations=citations,
            confidence=assessment.confidence,
            model=model,
            provider=provider,
            latency_ms=total_ms,
            usage=usage,
            context_chunks=len(prepared.context.items),
            evidence=prepared.evidence,
            retrieval_summary=self._retrieval_summary(prepared, top_k=request.top_k),
            model_information=ModelInformation(
                provider=provider,
                model=model,
                streaming=self._llm.supports_streaming,
                capabilities=self._llm.capabilities(),
                usage=usage,
                usage_estimated=True,
                generation_ms=round(generation_ms, 2),
            ),
            grounding_status=grounding_status,  # type: ignore[arg-type]
            verification_status=verification.status,
            warnings=warnings,
            latency_information=LatencyInformation(
                retrieval_ms=prepared.retrieval_ms,
                context_ms=prepared.context_ms,
                generation_ms=round(generation_ms, 2),
                validation_ms=validation_ms,
                total_ms=total_ms,
            ),
        )

    async def _prepare_conversation(
        self, tenant: TenantContext, request: ChatQueryRequest, workspace_id: UUID
    ) -> tuple[Conversation, list[Message]]:
        if request.conversation_id is not None:
            conversation = await self._owned_conversation(tenant, request.conversation_id)
            async with self._database.read_only() as session:
                history = (
                    await MessageRepository(session).list_for_conversation(
                        conversation.id, limit=self._history_messages, newest_first=True
                    )
                    if request.use_history and self._history_messages
                    else []
                )
            return conversation, history
        title = snippet(request.question, length=80) or DEFAULT_TITLE
        conversation = await self._new_conversation(tenant, workspace_id, title)
        return conversation, []

    async def _new_conversation(
        self, tenant: TenantContext, workspace_id: UUID, title: str
    ) -> Conversation:
        now = utcnow()
        expires_at = (
            now + timedelta(days=self._conversation_ttl_days)
            if self._conversation_ttl_days
            else None
        )
        async with self._database.transaction() as session:
            return await ConversationRepository(session).add(
                Conversation(
                    organization_id=tenant.organization_id,
                    workspace_id=workspace_id,
                    user_id=tenant.user_id,
                    title=title,
                    expires_at=expires_at,
                )
            )

    async def _owned_conversation(
        self, tenant: TenantContext, conversation_id: UUID
    ) -> Conversation:
        async with self._database.read_only() as session:
            conversation = await ConversationRepository(session).get(conversation_id)
        if (
            conversation is None
            or conversation.organization_id != tenant.organization_id
            or conversation.user_id != tenant.user_id
        ):
            raise NotFoundError("Conversation not found.")
        tenant.assert_workspace_access(conversation.workspace_id)
        if self._is_expired(conversation):
            raise NotFoundError("Conversation has expired.")
        return conversation

    def _is_expired(self, conversation: Conversation) -> bool:
        expires_at = getattr(conversation, "expires_at", None)
        return bool(expires_at and expires_at <= utcnow())

    @staticmethod
    def _workspace(tenant: TenantContext) -> UUID:
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before asking questions.", code="workspace_required"
            )
        return tenant.workspace_id

    @staticmethod
    def _read_conversation(conversation: Conversation) -> ConversationRead:
        return ConversationRead(
            id=conversation.id,
            workspace_id=conversation.workspace_id,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            expires_at=getattr(conversation, "expires_at", None),
        )

    @staticmethod
    def _read_message(message: Message) -> MessageRead:
        return MessageRead(
            id=message.id,
            conversation_id=message.conversation_id,
            role=message.role,
            content=message.content,
            citations=message.citations or [],
            evidence=getattr(message, "evidence", None) or [],
            created_at=message.created_at,
        )

    # ---------------------------------------------------- citation verification
    async def _verify_against_database(
        self, tenant: TenantContext, citations: list, context: AssembledContext
    ) -> list[str]:
        issues: list[str] = []
        by_chunk = {str(item.hit.chunk_id): item for item in context.items}
        async with self._database.read_only() as session:
            for citation in citations:
                item = by_chunk.get(str(citation.chunk_id))
                if item is None:
                    issues.append("citation_not_in_evidence")
                    continue
                chunk = await session.get(DocumentChunk, citation.chunk_id)
                if (
                    chunk is None
                    or chunk.organization_id != tenant.organization_id
                    or chunk.workspace_id != tenant.workspace_id
                ):
                    issues.append("citation_chunk_missing")
                    continue
                if chunk.document_id != citation.document_id:
                    issues.append("citation_chunk_document_mismatch")
                    continue
                document = await session.get(Document, citation.document_id)
                if document is None or document.deleted_at is not None:
                    issues.append("citation_document_missing")
                    continue
                version = await session.get(DocumentVersion, chunk.document_version_id)
                if (
                    version is not None
                    and citation.document_version is not None
                    and version.version != citation.document_version
                ):
                    issues.append("citation_version_mismatch")
                    continue
                text = chunk.content
                if chunk.parent_chunk_id is not None:
                    parent = await session.get(DocumentChunk, chunk.parent_chunk_id)
                    if parent is not None:
                        text = parent.content
                if citation.quote and not quote_is_verbatim(citation.quote, text):
                    issues.append("citation_quote_mismatch")
        return list(dict.fromkeys(issues))

    async def _verify_citation_payload(
        self, tenant: TenantContext, payload: dict[str, Any]
    ) -> list[str]:
        try:
            chunk_id = UUID(str(payload.get("chunk_id")))
            document_id = UUID(str(payload.get("document_id")))
        except (TypeError, ValueError):
            return ["citation_payload_invalid"]
        async with self._database.read_only() as session:
            chunk = await session.get(DocumentChunk, chunk_id)
            if (
                chunk is None
                or chunk.organization_id != tenant.organization_id
                or chunk.workspace_id != tenant.workspace_id
            ):
                return ["citation_chunk_missing"]
            if chunk.document_id != document_id:
                return ["citation_chunk_document_mismatch"]
            document = await session.get(Document, document_id)
            if document is None or document.deleted_at is not None:
                return ["citation_document_missing"]
            text = chunk.content
            if chunk.parent_chunk_id is not None:
                parent = await session.get(DocumentChunk, chunk.parent_chunk_id)
                if parent is not None:
                    text = parent.content
            quote = str(payload.get("quote") or "")
            if quote and not quote_is_verbatim(quote, text):
                return ["citation_quote_mismatch"]
            version = await session.get(DocumentVersion, chunk.document_version_id)
            claimed = payload.get("document_version")
            if version is not None and claimed is not None and version.version != claimed:
                return ["citation_version_mismatch"]
        return []


__all__ = ["DEFAULT_TITLE", "GenerationService"]
