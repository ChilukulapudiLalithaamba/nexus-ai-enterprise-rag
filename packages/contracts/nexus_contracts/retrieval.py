"""Retrieval API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RetrievalStrategy = Literal["hybrid", "semantic_only", "lexical_only", "dense", "sparse"]
VersionPolicy = Literal["current", "all", "specific"]

#: Strategies accepted by the API, with the legacy aliases mapped to the new names.
STRATEGY_ALIASES: dict[str, str] = {
    "dense": "semantic_only",
    "sparse": "lexical_only",
}


class RetrievalFilters(BaseModel):
    """Structured filters applied in SQL to dense and lexical retrieval alike."""

    model_config = ConfigDict(extra="forbid")

    document_ids: list[UUID] | None = Field(default=None, max_length=100)
    mime_types: list[str] | None = Field(default=None, max_length=20)
    uploaded_after: str | None = Field(default=None, description="ISO-8601 timestamp")
    uploaded_before: str | None = Field(default=None, description="ISO-8601 timestamp")
    modified_after: str | None = Field(default=None, description="ISO-8601 timestamp")
    modified_before: str | None = Field(default=None, description="ISO-8601 timestamp")
    document_version: int | None = Field(default=None, ge=1, le=1_000_000)
    version_policy: VersionPolicy = "current"
    page_numbers: list[int] | None = Field(default=None, max_length=200)
    sections: list[str] | None = Field(default=None, max_length=20)
    author: str | None = Field(default=None, max_length=200)
    custom: dict[str, str] | None = Field(default=None, max_length=20)

    @field_validator("uploaded_after", "uploaded_before", "modified_after", "modified_before")
    @classmethod
    def _valid_timestamp(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from datetime import datetime

        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("expected an ISO-8601 timestamp") from exc
        return value

    @field_validator("page_numbers")
    @classmethod
    def _valid_pages(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(page < 1 for page in value):
            raise ValueError("page numbers must be 1 or greater")
        return value

    @field_validator("sections")
    @classmethod
    def _valid_sections(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [section.strip() for section in value if section.strip()]
        if any(len(section) > 255 for section in cleaned):
            raise ValueError("a section heading must be 255 characters or fewer")
        return cleaned or None

    @field_validator("custom")
    @classmethod
    def _valid_custom(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        for key, item in value.items():
            if not key or len(key) > 64:
                raise ValueError("a custom metadata key must be 1 to 64 characters")
            if len(item) > 500:
                raise ValueError("a custom metadata value must be 500 characters or fewer")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> RetrievalFilters:
        if self.version_policy == "specific" and self.document_version is None:
            raise ValueError("version_policy 'specific' requires document_version")
        if self.version_policy != "specific" and self.document_version is not None:
            raise ValueError("document_version requires version_policy 'specific'")
        return self


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=8, ge=1, le=50)
    strategy: RetrievalStrategy = "hybrid"
    filters: RetrievalFilters = Field(default_factory=RetrievalFilters)
    rerank: bool = False
    rerank_top_n: int = Field(default=20, ge=1, le=100)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)
    multi_query: bool = False
    expand_parents: bool = False
    diversify: bool = True
    max_per_document: int = Field(default=2, ge=1, le=20)
    candidate_limit: int | None = Field(default=None, ge=1, le=500)

    @field_validator("strategy")
    @classmethod
    def _known_strategy(cls, value: str) -> str:
        if value not in ("hybrid", "semantic_only", "lexical_only", "dense", "sparse"):
            raise ValueError(f"unknown retrieval strategy: {value}")
        return value


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    chunk_id: UUID
    document_id: UUID
    document_title: str
    content: str
    score: float
    ordinal: int
    page_number: int | None = None
    document_version: int | None = None
    parent_chunk_id: UUID | None = None
    parent_content: str | None = None
    section_heading: str | None = None
    retrieval_method: str | None = None
    dense_score: float | None = None
    sparse_score: float | None = None
    rrf_score: float | None = None
    rerank_score: float | None = None
    final_rank: int | None = None
    uploaded_at: datetime | None = None
    version_created_at: datetime | None = None
    file_modified_at: str | None = None
    explanation: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalTimings(BaseModel):
    preprocessing_ms: float = 0.0
    dense_ms: float = 0.0
    lexical_ms: float = 0.0
    fusion_ms: float = 0.0
    expansion_ms: float = 0.0
    rerank_ms: float = 0.0
    total_ms: float = 0.0


class SearchResponse(BaseModel):
    query: str
    original_query: str = ""
    processed_query: str = ""
    strategy: RetrievalStrategy
    results: list[RetrievedChunk]
    latency_ms: float
    queries: list[str] = Field(default_factory=list)
    query_expansions: list[str] = Field(default_factory=list)
    timings: RetrievalTimings = Field(default_factory=RetrievalTimings)
    candidate_counts: dict[str, int] = Field(default_factory=dict)
    applied_filters: dict[str, Any] = Field(default_factory=dict)
    reranked: bool = False
    warnings: list[str] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)


class IndexStatus(BaseModel):
    document_id: UUID
    chunk_count: int
    embedded_chunks: int
    ready: bool


class StrategyInfo(BaseModel):
    name: str
    description: str
    uses_dense: bool
    uses_lexical: bool
    default_rerank: bool


class StrategiesResponse(BaseModel):
    strategies: list[StrategyInfo]
    default: str
    legacy_aliases: dict[str, str] = Field(default_factory=dict)


class RetrievalHealth(BaseModel):
    ready: bool
    backend: str
    database_dialect: str
    dense_retriever: str
    lexical_retriever: str
    embedding_model: str = ""
    embedding_model_version: str = ""
    embedding_dimensions: int = 0
    reranker: str
    reranker_available: bool
    database_healthy: bool
    notes: list[str] = Field(default_factory=list)


__all__ = [
    "STRATEGY_ALIASES",
    "IndexStatus",
    "RetrievalFilters",
    "RetrievalHealth",
    "RetrievalStrategy",
    "RetrievalTimings",
    "RetrievedChunk",
    "SearchRequest",
    "SearchResponse",
    "StrategiesResponse",
    "StrategyInfo",
    "VersionPolicy",
]
