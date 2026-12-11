"""Conversational grounded-RAG API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from nexus_common.enums import MessageRole
from pydantic import BaseModel, ConfigDict, Field

from nexus_contracts.retrieval import RetrievalStrategy

GroundingStatus = Literal[
    "grounded", "insufficient_evidence", "no_evidence", "not_verified"
]
VerificationStatus = Literal["verified", "needs_revision", "unverified"]


class ChatQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    strategy: RetrievalStrategy = "hybrid"
    rerank: bool = False
    expand_parents: bool = False
    use_history: bool = True


class EvidenceRead(BaseModel):
    """One piece of evidence sent to the model and shown to the user."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(description="Stable id such as E1")
    chunk_id: UUID
    document_id: UUID
    document_title: str
    document_version: int | None = None
    page_number: int | None = None
    section_heading: str | None = None
    text: str
    retrieval_strategy: str
    dense_score: float | None = None
    sparse_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    score: float
    ordinal: int


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: UUID
    document_id: UUID
    document_title: str
    page_number: int | None = None
    section_heading: str | None = None
    document_version: int | None = None
    evidence_id: str | None = None
    ordinal: int
    quote: str = Field(description="Verbatim excerpt used to support the answer")
    score: float


class RetrievalSummary(BaseModel):
    strategy: str
    queries: list[str] = Field(default_factory=list)
    top_k: int = 0
    candidate_counts: dict[str, int] = Field(default_factory=dict)
    selected_results: int = 0
    context_items: int = 0
    context_tokens: int = 0
    dropped: int = 0
    truncated: bool = False
    reranked: bool = False


class ModelInformation(BaseModel):
    provider: str
    model: str
    streaming: bool = False
    capabilities: dict[str, Any] = Field(default_factory=dict)
    usage: dict[str, int] = Field(default_factory=dict)
    usage_estimated: bool = True
    generation_ms: float = 0.0


class LatencyInformation(BaseModel):
    retrieval_ms: float = 0.0
    context_ms: float = 0.0
    generation_ms: float = 0.0
    validation_ms: float = 0.0
    total_ms: float = 0.0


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
    evidence: list[EvidenceRead] = Field(default_factory=list)
    retrieval_summary: RetrievalSummary | None = None
    model_information: ModelInformation | None = None
    grounding_status: GroundingStatus = "not_verified"
    verification_status: VerificationStatus = "unverified"
    warnings: list[str] = Field(default_factory=list)
    latency_information: LatencyInformation | None = None


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: UUID


class VerifyResponse(BaseModel):
    message_id: UUID
    conversation_id: UUID
    status: VerificationStatus
    citations_checked: int
    citations_valid: int
    evidence_count: int
    issues: list[str] = Field(default_factory=list)
    checked_at: datetime


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: MessageRole
    content: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=120)


class ConversationRename(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)


class ConversationDetail(BaseModel):
    conversation: ConversationRead
    messages: list[MessageRead] = Field(default_factory=list)


class AnswerFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Literal["helpful", "not_helpful"]
    comment: str | None = Field(default=None, max_length=1000)


__all__ = [
    "AnswerFeedback",
    "ChatAnswer",
    "ChatQueryRequest",
    "Citation",
    "ConversationCreate",
    "ConversationDetail",
    "ConversationRead",
    "ConversationRename",
    "EvidenceRead",
    "GroundingStatus",
    "LatencyInformation",
    "MessageRead",
    "ModelInformation",
    "RetrievalSummary",
    "VerificationStatus",
    "VerifyRequest",
    "VerifyResponse",
]
