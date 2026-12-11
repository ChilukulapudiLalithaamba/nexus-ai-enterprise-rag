"""Deterministic citation checks for RAG answers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CitationEvaluation:
    total_citations: int
    valid_citations: int
    missing_citations: int
    unsupported_citations: int
    coverage: float
    correctness: float


def evaluate_citations(
    citation_ids: list[str],
    retrieved_ids: list[str],
    *,
    expected_minimum: int = 1,
) -> CitationEvaluation:
    retrieved = set(retrieved_ids)
    valid = [citation for citation in citation_ids if citation in retrieved]
    unsupported = len(citation_ids) - len(valid)
    missing = max(0, expected_minimum - len(citation_ids))
    total = len(citation_ids)
    coverage = 1.0 if total >= expected_minimum else 0.0
    correctness = (len(valid) / total) if total else 0.0
    return CitationEvaluation(
        total_citations=total,
        valid_citations=len(valid),
        missing_citations=missing,
        unsupported_citations=unsupported,
        coverage=coverage,
        correctness=correctness,
    )
