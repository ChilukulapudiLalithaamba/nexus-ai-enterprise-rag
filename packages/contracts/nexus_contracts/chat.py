"""Conversational RAG API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from nexus_common.enums import MessageRole
from pydantic import BaseModel, ConfigDict, Field

from nexus_contracts.retrieval import RetrievalStrategy


class ChatQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    strategy: RetrievalStrategy = "hybrid"
    use_history: bool = True


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID
    document_id: UUID
    document_title: str
    page_number: int | None = None
    ordinal: int
    quote: str = Field(description="Verbatim excerpt used to support the answer")
    score: float


class ChatAnswer(BaseModel):
    conversation_id: UUID
    message_id: UUID
    answer: str
    grounded: bool = Field(description="True when the answer quotes retrieved sources only")
    insufficient_context: bool = False
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    model: str
    provider: str
    latency_ms: float
    usage: dict[str, int] = Field(default_factory=dict)
    context_chunks: int = 0


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: MessageRole
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(BaseModel):
    conversation: ConversationRead
    messages: list[MessageRead] = Field(default_factory=list)


class AnswerFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Literal["helpful", "not_helpful"]
    comment: str | None = Field(default=None, max_length=1000)
