"""Unit tests for context engineering, evidence mapping and citation checks."""

from __future__ import annotations

from uuid import UUID

from ai_orchestrator.application.citations import (
    build_citations,
    build_evidence,
    select_quote,
)
from ai_orchestrator.application.context import ContextAssembler
from ai_orchestrator.application.verification import verify_answer
from nexus_contracts.chat import Citation
from retrieval_service.application.interfaces import SearchHit


def hit(
    content: str,
    *,
    number: int = 1,
    score: float = 0.5,
    document: int = 1,
    parent_content: str | None = None,
    page: int | None = 1,
    section: str | None = "Overview",
    version: int | None = 2,
) -> SearchHit:
    return SearchHit(
        chunk_id=UUID(int=number),
        document_id=UUID(int=document),
        document_title=f"doc-{document}",
        content=content,
        ordinal=number - 1,
        score=score,
        page_number=page,
        section_heading=section,
        document_version=version,
        retrieval_method="hybrid_rrf",
        dense_score=0.4,
        sparse_score=1.2,
        rrf_score=0.03,
        parent_content=parent_content,
    )


def test_budget_drops_items_instead_of_truncating() -> None:
    assembler = ContextAssembler(max_context_tokens=140, max_items=5)
    context = assembler.assemble([hit("word " * 300, number=1)])
    assert context.is_empty or not context.truncated
    assert context.truncated is True
    assert context.dropped == 1


def test_source_diversity_caps_items_per_document() -> None:
    assembler = ContextAssembler(max_per_document=2, max_items=5)
    context = assembler.assemble(
        [hit(f"Fact {index} " + "text " * 20, number=index) for index in range(1, 5)]
    )
    assert len(context.items) == 2
    assert context.dropped == 2


def test_duplicate_evidence_is_removed() -> None:
    assembler = ContextAssembler()
    context = assembler.assemble(
        [
            hit("The retention period is 365 days.", number=1),
            hit("The retention period is 365 days.", number=2, document=2),
        ]
    )
    assert len(context.items) == 1


def test_parent_content_is_preferred_and_attached() -> None:
    assembler = ContextAssembler()
    child = "Retention is 365 days."
    parent = "Retention policy. Retention is 365 days. Audit events are kept for 730 days."
    context = assembler.assemble([hit(child, parent_content=parent)])
    assert context.items[0].text == parent
    evidence = build_evidence(context)
    assert evidence[0].text == parent
    assert evidence[0].chunk_id == UUID(int=1)


def test_evidence_keeps_provenance_and_scores() -> None:
    assembler = ContextAssembler()
    context = assembler.assemble([hit("Retention is 365 days.", page=4, section="Policy")])
    evidence = build_evidence(context)[0]
    assert evidence.evidence_id == "E1"
    assert evidence.document_version == 2
    assert evidence.page_number == 4
    assert evidence.section_heading == "Policy"
    assert evidence.retrieval_strategy == "hybrid_rrf"
    assert evidence.dense_score == 0.4
    assert evidence.sparse_score == 1.2
    assert "E1" in context.render()
    assert "version 2" in context.render()
    assert "page 4" in context.render()


def test_min_score_drops_weak_evidence() -> None:
    assembler = ContextAssembler(min_score=0.3)
    context = assembler.assemble([hit("weak", score=0.1), hit("strong", score=0.9, number=2)])
    assert [item.text for item in context.items] == ["strong"]


def test_compressor_is_used_before_dropping() -> None:
    calls: list[int] = []

    def compressor(text: str, budget: int) -> str:
        calls.append(budget)
        return text[:200]

    assembler = ContextAssembler(max_context_tokens=120, compressor=compressor)
    context = assembler.assemble([hit("sentence " * 200)])
    assert calls, "the compressor must be consulted when text does not fit"
    assert context.items and len(context.items[0].text) <= 200


def test_citation_maps_to_evidence_and_quote_is_verbatim() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days.")])
    answer = "Retention is 365 days. [1]"
    citations = build_citations(answer, context)
    assert len(citations) == 1
    assert citations[0].evidence_id == "E1"
    assert citations[0].document_version == 2
    assert citations[0].section_heading == "Overview"
    assert citations[0].quote in "Retention is 365 days."
    assert verify_answer(answer=answer, citations=citations, context=context).status == "verified"


def test_unknown_marker_needs_revision() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days.")])
    result = verify_answer(
        answer="Retention is 365 days. [7]", citations=[], context=context
    )
    assert result.status == "needs_revision"
    assert "unknown_citation_markers" in result.issues


def test_missing_citations_need_revision() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days.")])
    result = verify_answer(
        answer="Retention is 365 days for all customers.", citations=[], context=context
    )
    assert result.status == "needs_revision"
    assert "missing_citations" in result.issues


def test_non_verbatim_quote_needs_revision() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days.")])
    item = context.items[0]
    citation = Citation(
        chunk_id=item.hit.chunk_id,
        document_id=item.hit.document_id,
        document_title=item.hit.document_title,
        ordinal=item.hit.ordinal,
        quote="Retention is forever.",
        score=item.hit.score,
        evidence_id=item.evidence_id,
    )
    result = verify_answer(
        answer="Retention is 365 days. [1]", citations=[citation], context=context
    )
    assert result.status == "needs_revision"
    assert "quote_not_verbatim" in result.issues


def test_page_mismatch_needs_revision() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days.", page=2)])
    item = context.items[0]
    citation = Citation(
        chunk_id=item.hit.chunk_id,
        document_id=item.hit.document_id,
        document_title=item.hit.document_title,
        page_number=9,
        ordinal=item.hit.ordinal,
        quote="Retention is 365 days.",
        score=item.hit.score,
    )
    result = verify_answer(
        answer="Retention is 365 days. [1]", citations=[citation], context=context
    )
    assert "page_mismatch" in result.issues


def test_select_quote_returns_source_sentence() -> None:
    context = ContextAssembler().assemble(
        [hit("Intro sentence that is long enough. Retention is 365 days. Closing sentence.")]
    )
    quote = select_quote(context.items[0], "How long is retention?")
    assert quote in context.items[0].text
