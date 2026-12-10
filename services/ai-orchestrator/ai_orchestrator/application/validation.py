"""Answer validation and uncertainty handling.

Checks that an answer is grounded in the retrieved context:

* the answer is not empty or a truncated fragment,
* it is not the ``INSUFFICIENT_CONTEXT`` sentinel,
* every ``[n]`` marker points at a real source,
* a non-empty context produced at least one citation.

``confidence`` is a documented heuristic, not a calibrated probability: it
combines the strongest retrieval score with citation coverage.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from nexus_ai_core.providers.extractive import INSUFFICIENT_CONTEXT
from nexus_contracts.chat import Citation

from ai_orchestrator.application.citations import extract_markers, invalid_markers
from ai_orchestrator.application.context import AssembledContext

MIN_GROUNDED_CHARS = 20


@dataclass(frozen=True)
class AnswerAssessment:
    grounded: bool
    confidence: float
    insufficient_context: bool
    issues: list[str] = field(default_factory=list)
    cited_markers: list[int] = field(default_factory=list)
    coverage: float = 0.0


class AnswerValidator:
    def __init__(self, *, min_chars: int = MIN_GROUNDED_CHARS) -> None:
        self._min_chars = min_chars

    def assess(
        self,
        *,
        answer: str,
        context: AssembledContext,
        citations: list[Citation],
    ) -> AnswerAssessment:
        cleaned = (answer or "").strip()
        issues: list[str] = []

        if not cleaned:
            return AnswerAssessment(
                grounded=False,
                confidence=0.0,
                insufficient_context=True,
                issues=["empty_answer"],
            )

        if INSUFFICIENT_CONTEXT in cleaned and len(cleaned) <= len(INSUFFICIENT_CONTEXT) + 40:
            return AnswerAssessment(
                grounded=False,
                confidence=0.0,
                insufficient_context=True,
                issues=["insufficient_context"],
            )

        markers = extract_markers(cleaned)
        unknown = invalid_markers(cleaned, context)
        if unknown:
            issues.append("unknown_citation_markers")

        if len(cleaned) < self._min_chars:
            issues.append("answer_too_short")

        if not markers and not context.is_empty:
            issues.append("missing_citations")

        if citations:
            for citation in citations:
                if citation.quote and citation.quote not in (
                    _source_content(context, citation)
                ):
                    issues.append("quote_not_verbatim")
                    break

        valid_markers = [marker for marker in markers if marker not in unknown]
        coverage = (
            len(valid_markers) / max(1, len(context.items)) if context.items else 0.0
        )
        top_score = max((item.hit.score for item in context.items), default=0.0)
        strength = min(1.0, top_score / 0.8)

        confidence = 0.0
        grounded = bool(markers) and not unknown and "answer_too_short" not in issues
        if grounded:
            confidence = min(0.95, 0.55 * strength + 0.45 * coverage)
        if issues:
            confidence *= 0.8
        confidence = round(max(0.0, min(confidence, 0.95)), 4)

        return AnswerAssessment(
            grounded=grounded,
            confidence=confidence,
            insufficient_context=False,
            issues=issues,
            cited_markers=valid_markers,
            coverage=round(coverage, 4),
        )


def _source_content(context: AssembledContext, citation: Citation) -> str:
    for item in context.items:
        if item.hit.chunk_id == citation.chunk_id:
            return item.hit.content
    return ""


__all__ = ["MIN_GROUNDED_CHARS", "AnswerAssessment", "AnswerValidator"]
