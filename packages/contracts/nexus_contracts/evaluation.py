"""Evaluation framework API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from nexus_common.enums import EvaluationStatus
from pydantic import BaseModel, ConfigDict, Field


class EvalCase(BaseModel):
    """One labelled question in an evaluation dataset."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=120)
    question: str = Field(min_length=1, max_length=2000)
    expected_answer: str | None = None
    relevant_chunk_ids: list[str] = Field(default_factory=list)
    relevant_document_titles: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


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
