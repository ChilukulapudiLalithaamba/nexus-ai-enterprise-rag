"""Evaluation framework API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from nexus_common.enums import EvaluationStatus
from pydantic import BaseModel, ConfigDict, Field, field_validator

COMPARISON_STRATEGIES: tuple[str, ...] = (
    "semantic_only",
    "lexical_only",
    "hybrid",
    "hybrid_rerank",
    "hybrid_multi_query",
)

STRATEGY_LABELS: dict[str, str] = {
    "semantic_only": "Semantic only (cosine)",
    "lexical_only": "Lexical only (BM25)",
    "hybrid": "Hybrid (dense + lexical, RRF)",
    "hybrid_rerank": "Hybrid + reranking",
    "hybrid_multi_query": "Hybrid + multi-query",
}


class EvalCase(BaseModel):
    """One labelled question in an evaluation dataset."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=120)
    question: str = Field(min_length=1, max_length=2000)
    expected_answer: str | None = None
    relevant_chunk_ids: list[str] = Field(default_factory=list)
    relevant_document_titles: list[str] = Field(default_factory=list)
    relevance_grades: dict[str, int] = Field(
        default_factory=dict,
        description="Optional graded relevance by document title: 0 (irrelevant) to 3.",
    )
    expected_metadata: dict[str, str] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)

    @field_validator("relevance_grades")
    @classmethod
    def _valid_grades(cls, value: dict[str, int]) -> dict[str, int]:
        for title, grade in value.items():
            if not title.strip():
                raise ValueError("a relevance grade needs a non-empty title")
            if grade < 0 or grade > 3:
                raise ValueError("relevance grades must be between 0 and 3")
        return value


class EvalDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    version: str = "1.0.0"
    cases: list[EvalCase] = Field(min_length=1)


class MetricResult(BaseModel):
    name: str
    value: float
    k: int | None = None
    description: str | None = None


class EvalRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_name: str = Field(min_length=1, max_length=200)
    top_k: int = Field(default=5, ge=1, le=20)
    strategy: str = "hybrid"
    include_answer_quality: bool = False


class EvalRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    dataset_name: str
    dataset_version: str
    status: EvaluationStatus
    top_k: int
    strategy: str = "hybrid"
    metrics: dict[str, Any] = Field(default_factory=dict)
    case_count: int
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class EvalReport(BaseModel):
    run: EvalRunRead
    metrics: list[MetricResult] = Field(default_factory=list)
    per_case: list[dict[str, Any]] = Field(default_factory=list)
    summary: str


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_name: str = Field(min_length=1, max_length=200)
    top_k: int = Field(default=5, ge=1, le=20)
    strategies: list[str] = Field(
        default_factory=lambda: list(COMPARISON_STRATEGIES), min_length=1, max_length=5
    )

    @field_validator("strategies")
    @classmethod
    def _known(cls, value: list[str]) -> list[str]:
        unknown = [item for item in value if item not in COMPARISON_STRATEGIES]
        if unknown:
            raise ValueError(
                f"unknown comparison strategy: {unknown}; "
                f"supported: {list(COMPARISON_STRATEGIES)}"
            )
        return list(dict.fromkeys(value))


class StrategyComparison(BaseModel):
    name: str
    label: str
    rerank_requested: bool
    multi_query_requested: bool
    reranked_results: bool
    metrics: dict[str, float] = Field(default_factory=dict)
    latency_ms: dict[str, float] = Field(default_factory=dict)
    candidate_counts: dict[str, float] = Field(default_factory=dict)
    cases_without_relevance: int = 0
    warnings: list[str] = Field(default_factory=list)
    per_case: list[dict[str, Any]] = Field(default_factory=list)


class ComparisonReport(BaseModel):
    run_id: UUID | None = None
    dataset_name: str
    dataset_version: str
    top_k: int
    generated_at: datetime
    case_count: int
    strategies: list[StrategyComparison]
    best_by_metric: dict[str, str] = Field(default_factory=dict)
    summary: str


__all__ = [
    "COMPARISON_STRATEGIES",
    "STRATEGY_LABELS",
    "ComparisonReport",
    "ComparisonRequest",
    "EvalCase",
    "EvalDataset",
    "EvalReport",
    "EvalRunRead",
    "EvalRunRequest",
    "MetricResult",
    "StrategyComparison",
]
