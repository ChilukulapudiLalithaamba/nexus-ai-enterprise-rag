"""Context assembly, prompt, citation and validation unit tests."""

from __future__ import annotations

import pytest
from ai_orchestrator.application.citations import build_citations, extract_markers
from ai_orchestrator.application.context import ContextAssembler
from ai_orchestrator.application.prompts import NO_SOURCES_MESSAGE, build_messages
from ai_orchestrator.application.query import RuleBasedRewriter
from ai_orchestrator.application.validation import AnswerValidator
from nexus_ai_core.providers.base import ChatMessage
from nexus_ai_core.providers.extractive import (
    INSUFFICIENT_CONTEXT,
    ExtractiveGroundedProvider,
)
from nexus_common.ids import new_uuid
from retrieval_service.application.interfaces import SearchHit


def hit(content: str, *, score: float = 0.8, title: str = "policy", ordinal: int = 0) -> SearchHit:
    return SearchHit(
        chunk_id=new_uuid(),
        document_id=new_uuid(),
        document_title=title,
        content=content,
        ordinal=ordinal,
        score=score,
        page_number=1,
    )


def test_assembler_deduplicates_and_counts_budget() -> None:
    assembler = ContextAssembler(max_context_tokens=150, max_items=3)
    first = hit("Customer documents are retained for 365 days after upload.")
    duplicate = hit("Customer documents are retained for 365 days after upload.")
    second = hit("Backups run every six hours.")
    context = assembler.assemble([first, duplicate, second])
    assert len(context.items) == 2
    assert context.dropped == 1
    assert [item.marker for item in context.items] == [1, 2]
    assert "SOURCES:" in context.render()
    assert "[1]" in context.render()


def test_assembler_marks_truncation() -> None:
    assembler = ContextAssembler(max_context_tokens=100, max_items=5)
    long_hit = hit("word " * 200)
    context = assembler.assemble([long_hit])
    assert context.items == ()
    assert context.truncated is True
    assert assembler.assemble([]).is_empty is True


def test_rule_based_rewriter_strips_conversation_filler() -> None:
    rewriter = RuleBasedRewriter()
    import asyncio

    assert asyncio.run(rewriter.rewrite("Hey, can you please tell me how long retention is?")) == (
        "how long retention is"
    )


def test_prompt_contains_strict_rules_and_sources() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days.")])
    messages = build_messages(question="How long?", context_block=context.render())
    assert messages[0].role == "system"
    assert "ONLY the numbered sources" in messages[0].content
    assert "SOURCES:" in messages[1].content
    assert "QUESTION: How long?" in messages[1].content


def test_citations_only_for_valid_markers_and_quotes_are_verbatim() -> None:
    context = ContextAssembler().assemble([hit("Retention is 365 days for customer documents.")])
    citations = build_citations("Retention is 365 days [1] and also [7].", context)
    assert len(citations) == 1
    assert citations[0].quote in context.items[0].hit.content
    assert extract_markers("a [2] b [1] [2]") == [2, 1]


def test_validator_flags_missing_citations_and_insufficient_context() -> None:
    validator = AnswerValidator()
    context = ContextAssembler().assemble([hit("Retention is 365 days.")])
    missing = validator.assess(answer="Retention is 365 days.", context=context, citations=[])
    assert missing.grounded is False
    assert "missing_citations" in missing.issues

    grounded = validator.assess(
        answer="Customer documents are retained for 365 days [1].",
        context=context,
        citations=build_citations("Customer documents are retained for 365 days [1].", context),
    )
    assert grounded.grounded is True
    assert 0 < grounded.confidence <= 0.95

    insufficient = validator.assess(answer=INSUFFICIENT_CONTEXT, context=context, citations=[])
    assert insufficient.insufficient_context is True
    assert insufficient.confidence == 0.0


async def test_extractive_provider_quotes_only_source_sentences() -> None:
    provider = ExtractiveGroundedProvider()
    prompt = (
        "SOURCES:\n[1] (policy, page 1)\nCustomer documents are retained for 365 days after "
        "upload. Backups run every six hours.\n\nQUESTION: How long are documents retained?\n\n"
        "Answer with citations."
    )
    response = await provider.complete([ChatMessage(role="user", content=prompt)])
    assert "[1]" in response.text
    assert "365 days" in response.text
    assert response.provider == "extractive"


async def test_extractive_provider_reports_insufficient_context() -> None:
    provider = ExtractiveGroundedProvider()
    prompt = (
        "SOURCES:\n[1] (policy, page 1)\nBackups run every six hours.\n\n"
        "QUESTION: What is the holiday allowance?\n\nAnswer with citations."
    )
    response = await provider.complete([ChatMessage(role="user", content=prompt)])
    assert response.text == INSUFFICIENT_CONTEXT
    assert response.finish_reason == "insufficient_context"


def test_no_sources_message_is_explicit() -> None:
    assert "No indexed documents" in NO_SOURCES_MESSAGE


@pytest.mark.parametrize("max_tokens", [0, 50])
def test_assembler_rejects_invalid_budget(max_tokens: int) -> None:
    with pytest.raises(ValueError):
        ContextAssembler(max_context_tokens=max_tokens)
