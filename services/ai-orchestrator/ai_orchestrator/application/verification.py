"""Citation and answer verification (pure checks over the evidence set).

Database checks (document exists, chunk belongs to document, version is current,
page/section still match) happen in the generation service, which owns the
session. This module checks structure: markers, evidence mapping, quotes and
answer shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from nexus_contracts.chat import Citation, VerificationStatus

from ai_orchestrator.application.citations import (
    extract_markers,
    invalid_markers,
    quote_is_verbatim,
)
from ai_orchestrator.application.context import AssembledContext

MIN_ANSWER_CHARS = 20


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    issues: list[str] = field(default_factory=list)
    checked: int = 0
    valid: int = 0

    @property
    def requires_revision(self) -> bool:
        return self.status == "needs_revision"


def verify_answer(
    *,
    answer: str,
    citations: list[Citation],
    context: AssembledContext,
) -> VerificationResult:
    """Check an answer against the evidence it was allowed to use."""
    cleaned = (answer or "").strip()
    issues: list[str] = []
    checked = len(citations)
    valid = 0

    if not cleaned:
        return VerificationResult("needs_revision", ["empty_answer"], 0, 0)
    if len(cleaned) < MIN_ANSWER_CHARS:
        issues.append("answer_too_short")

    markers = extract_markers(cleaned)
    unknown = invalid_markers(cleaned, context)
    if unknown:
        issues.append("unknown_citation_markers")
    if not markers and not context.is_empty:
        issues.append("missing_citations")

    by_chunk = {str(item.hit.chunk_id): item for item in context.items}
    for citation in citations:
        item = by_chunk.get(str(citation.chunk_id))
        if item is None:
            issues.append("citation_not_in_evidence")
            continue
        if citation.evidence_id and citation.evidence_id != item.evidence_id:
            issues.append("evidence_id_mismatch")
            continue
        if citation.document_id != item.hit.document_id:
            issues.append("citation_document_mismatch")
            continue
        if citation.quote and not quote_is_verbatim(citation.quote, item.text):
            issues.append("quote_not_verbatim")
            continue
        if citation.page_number is not None and citation.page_number != item.hit.page_number:
            issues.append("page_mismatch")
            continue
        if (
            citation.section_heading is not None
            and citation.section_heading != item.hit.section_heading
        ):
            issues.append("section_mismatch")
            continue
        valid += 1

    unique_issues = list(dict.fromkeys(issues))
    if unique_issues or valid != checked:
        status: VerificationStatus = "needs_revision"
    elif checked == 0 and context.is_empty:
        status = "unverified"
    elif checked == 0:
        status = "needs_revision"
    else:
        status = "verified"
    return VerificationResult(status, unique_issues, checked, valid)


__all__ = ["MIN_ANSWER_CHARS", "VerificationResult", "verify_answer"]
