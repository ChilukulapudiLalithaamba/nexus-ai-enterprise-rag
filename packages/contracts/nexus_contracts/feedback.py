"""User feedback on grounded answers and agent executions (Phase 5.3)."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

FeedbackRating = Literal[
    "helpful",
    "partially_helpful",
    "not_helpful",
    "incorrect_citation",
    "missing_evidence",
    "outdated_information",
    "contradictory_answer",
]
FeedbackTargetType = Literal["rag_answer", "agent_execution", "message"]


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: FeedbackTargetType
    target_id: UUID | None = None
    rating: FeedbackRating
    note: str | None = Field(default=None, max_length=1000)


class FeedbackSummary(BaseModel):
    total: int
    by_rating: dict[str, int]
    by_target_type: dict[str, int]
