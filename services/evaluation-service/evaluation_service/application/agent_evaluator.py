"""Deterministic metrics for agent executions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentEvaluation:
    completed: bool
    approval_required: bool
    approval_handled: bool
    citation_count: int
    evidence_count: int
    iteration_count: int
    max_iterations_respected: bool
    has_error: bool


def evaluate_agent_execution(execution: dict[str, object], *, max_iterations: int = 2) -> AgentEvaluation:
    status = str(execution.get("status", ""))
    completed = status in {"completed", "approved"}
    approval_required = bool(execution.get("review_required", False))
    approval_status = execution.get("approval_status")
    approval_handled = approval_status in {"approved", "rejected", "revision_requested"} if approval_required else True
    citations = execution.get("citations") or []
    evidence = execution.get("evidence") or []
    raw_iterations = execution.get("iterations", 0)
    iterations = int(raw_iterations) if isinstance(raw_iterations, (int, float, str)) else 0
    error = execution.get("error")
    return AgentEvaluation(
        completed=completed,
        approval_required=approval_required,
        approval_handled=approval_handled,
        citation_count=len(citations) if isinstance(citations, list) else 0,
        evidence_count=len(evidence) if isinstance(evidence, list) else 0,
        iteration_count=iterations,
        max_iterations_respected=iterations <= max_iterations,
        has_error=error is not None,
    )
