"""Retrieval API contracts (v1)."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

RetrievalStrategy = Literal["dense", "sparse", "hybrid"]


class RetrievalFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_ids: list[UUID] | None = Field(default=None, max_length=100)
    mime_types: list[str] | None = Field(default=None, max_length=20)
    uploaded_after: str | None = Field(default=None, description="ISO-8601 timestamp")


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=8, ge=1, le=50)
    strategy: RetrievalStrategy = "hybrid"
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)
    rerank: bool = False


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    chunk_id: UUID
    document_id: UUID
    document_title: str
    content: str
    score: float
    ordinal: int
    page_number: int | None = None
    dense_score: float | None = None
    sparse_score: float | None = None
    rerank_score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    query: str
    strategy: RetrievalStrategy
    results: list[RetrievedChunk]
    latency_ms: float
    stats: dict[str, Any] = Field(default_factory=dict)


class IndexStatus(BaseModel):
    document_id: UUID
    chunk_count: int
    embedded_chunks: int
    ready: bool
