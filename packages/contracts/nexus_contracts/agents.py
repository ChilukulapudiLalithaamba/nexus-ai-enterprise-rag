"""Multi-agent research, trace and human approval contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from nexus_contracts.chat import Citation, EvidenceRead
from nexus_contracts.retrieval import RetrievalStrategy

ExecutionStatus = Literal[
    "pending",
    "running",
    "awaiting_approval",
    "completed",
    "needs_revision",
    "rejected",
    "failed",
    "cancelled",
    "expired",
]
ApprovalStatus = Literal[
    "pending", "approved", "rejected", "revision_requested", "expired", "cancelled"
]
RiskLevel = Literal["low", "medium", "high"]
VerificationStatus = Literal["PASS", "FAIL", "NEEDS_REVIEW"]


class ResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=4000)
    conversation_id: UUID | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    strategy: RetrievalStrategy = "hybrid"
    max_subtasks: int = Field(default=4, ge=1, le=8)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)


class PlanStep(BaseModel):
    step: int
    subtask: str
    query: str


class ClaimRead(BaseModel):
    claim_id: str
    text: str
    supported: bool
    evidence_ids: list[str] = Field(default_factory=list)
    citation_ids: list[str] = Field(default_factory=list)
    contradicted: bool = False


class ContradictionStatement(BaseModel):
    text: str
    evidence_id: str
    document_title: str
    document_version: int | None = None


class ContradictionRead(BaseModel):
    topic: str
    statements: list[ContradictionStatement] = Field(default_factory=list)
    severity: Literal["low", "high"] = "high"


class AgentResult(BaseModel):
    answer: str
    status: ExecutionStatus
    plan: list[PlanStep] = Field(default_factory=list)
    mode: Literal["simple", "research"] = "simple"
    claims: list[ClaimRead] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    evidence: list[EvidenceRead] = Field(default_factory=list)
    contradictions: list[ContradictionRead] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = "NEEDS_REVIEW"
    verification_issues: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    review_required: bool = False
    approval: dict[str, Any] | None = None


class AgentExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    thread_id: str
    status: ExecutionStatus
    question: str
    risk_level: RiskLevel
    action_type: str
    mode: str | None = None
    plan: list[dict[str, Any]] = Field(default_factory=list)
    result: AgentResult | None = None
    error: str | None = None
    approval_id: UUID | None = None
    step_count: int = 0
    model_calls: int = 0
    retrieval_calls: int = 0
    trace_steps: int = 0
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None


class AgentTraceStepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    step: int
    node: str
    agent: str
    status: str
    started_at: datetime
    ended_at: datetime | None = None
    duration_ms: float = 0.0
    input_summary: str = ""
    output_summary: str = ""
    retrieval_refs: list[str] = Field(default_factory=list)
    model: str | None = None
    tokens_estimate: int = 0
    retries: int = 0
    error_category: str | None = None


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    status: ApprovalStatus
    action_type: str
    risk_level: RiskLevel
    reason: str
    plan: list[dict[str, Any]] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    proposed_answer: str = ""
    citations: list[dict[str, Any]] = Field(default_factory=list)
    requested_by: UUID | None = None
    requested_at: datetime
    expires_at: datetime | None = None
    decided_at: datetime | None = None
    reviewer_id: UUID | None = None
    reviewer_email: str | None = None
    decision_note: str | None = None


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=1000)


DEFAULT_RISK_LEVELS: list[RiskLevel] = ["high"]


class ApprovalPolicyRead(BaseModel):
    enabled: bool = True
    risk_levels: list[RiskLevel] = Field(default_factory=lambda: list(DEFAULT_RISK_LEVELS))
    action_types: list[str] = Field(default_factory=list)
    required_roles: list[str] = Field(default_factory=list)
    expires_after_minutes: int = 1440


class ApprovalPolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    risk_levels: list[RiskLevel] = Field(default_factory=lambda: list(DEFAULT_RISK_LEVELS))
    action_types: list[str] = Field(default_factory=list)
    required_roles: list[str] = Field(default_factory=list)
    expires_after_minutes: int = Field(default=1440, ge=5, le=10080)

    @field_validator("risk_levels")
    @classmethod
    def _valid_risks(cls, value: list[RiskLevel]) -> list[RiskLevel]:
        return list(dict.fromkeys(value))


class AgentStatusResponse(BaseModel):
    """Runtime information for /health and operators."""

    langgraph_available: bool
    checkpointer: str
    approval_enabled: bool
    limits: dict[str, int] = Field(default_factory=dict)


__all__ = [
    "AgentExecutionRead",
    "AgentResult",
    "AgentStatusResponse",
    "AgentTraceStepRead",
    "ApprovalDecision",
    "ApprovalPolicyRead",
    "ApprovalPolicyUpdate",
    "ApprovalRead",
    "ApprovalStatus",
    "ClaimRead",
    "ContradictionRead",
    "ContradictionStatement",
    "ExecutionStatus",
    "PlanStep",
    "ResearchRequest",
    "RiskLevel",
    "VerificationStatus",
]
