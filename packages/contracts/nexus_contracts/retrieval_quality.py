"""Retrieval quality, feedback and anonymized export contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from nexus_common.enums import RetrievalRating
from pydantic import BaseModel, ConfigDict, Field, model_validator

Rating = Literal["relevant", "partially_relevant", "not_relevant"]


class FeedbackCreate(BaseModel):
    """Feedback for one retrieved chunk. At least one target is required."""

    model_config = ConfigDict(extra="forbid")

    rating: Rating
    event_id: UUID | None = Field(default=None, description="Retrieval event to attach to")
    chunk_id: UUID | None = None
    document_id: UUID | None = None
    comment: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _has_target(self) -> FeedbackCreate:
        if self.event_id is None and self.chunk_id is None and self.document_id is None:
            raise ValueError("provide event_id, chunk_id or document_id")
        return self


class FeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_id: UUID | None = None
    chunk_id: UUID | None = None
    document_id: UUID | None = None
    rating: RetrievalRating
    comment: str | None = None
    created_at: datetime


class RetrievalQualitySummary(BaseModel):
    """Aggregates over one tenant and a time window. No query text is stored."""

    window_days: int
    requests: int
    empty_results: int
    empty_rate: float
    average_results: float
    average_latency_ms: float
    p95_latency_ms: float
    average_dense_ms: float
    average_lexical_ms: float
    average_rerank_ms: float
    failures: int
    reranked_requests: int
    strategy_usage: dict[str, int] = Field(default_factory=dict)
    feedback: dict[str, int] = Field(default_factory=dict)
    feedback_total: int = 0
    evaluation_runs: int = 0
    latest_evaluation_metrics: dict[str, float] = Field(default_factory=dict)
    latest_evaluation_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)


class AnonymizedFeedbackRecord(BaseModel):
    """One feedback row with all tenant identifiers removed."""

    rating: Rating
    strategy: str | None = None
    result_count: int | None = None
    latency_ms: float | None = None
    had_chunk: bool
    had_document: bool
    rated_on: str


class AnonymizedFeedbackExport(BaseModel):
    generated_at: datetime
    window_days: int
    record_count: int
    records: list[AnonymizedFeedbackRecord]
    notes: list[str] = Field(default_factory=list)


class QualitySnapshot(BaseModel):
    """Small dictionary used by the dashboard and the acceptance report."""

    requests: int = 0
    empty_rate: float = 0.0
    average_latency_ms: float = 0.0
    strategy_usage: dict[str, Any] = Field(default_factory=dict)


__all__ = [
    "AnonymizedFeedbackExport",
    "AnonymizedFeedbackRecord",
    "FeedbackCreate",
    "FeedbackRead",
    "QualitySnapshot",
    "Rating",
    "RetrievalQualitySummary",
]
