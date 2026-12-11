"""Deterministic checks for human approval handling."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ApprovalEvaluation:
    decision_recorded: bool
    unauthorized_blocked: bool
    duplicate_blocked: bool
    tenant_safe: bool


def evaluate_approval_scenario(
    *,
    decision_recorded: bool,
    unauthorized_blocked: bool,
    duplicate_blocked: bool,
    tenant_safe: bool,
) -> ApprovalEvaluation:
    return ApprovalEvaluation(
        decision_recorded=decision_recorded,
        unauthorized_blocked=unauthorized_blocked,
        duplicate_blocked=duplicate_blocked,
        tenant_safe=tenant_safe,
    )
