"""Retrieval components: query understanding, BM25, RRF, diversity, reranking."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast
from uuid import UUID

import pytest
from nexus_ai_core.exceptions import ProviderUnavailableError
from nexus_common.exceptions import ValidationError
from nexus_contracts.retrieval import RetrievalFilters, SearchRequest
from retrieval_service.application.bm25 import (
    Bm25Scorer,
    extract_phrases,
    matched_phrases,
    matched_terms,
    tokenize,
)
from retrieval_service.application.diversify import (
    content_fingerprint,
    deduplicate_content,
    diversify_hits,
    group_by_document,
)
from retrieval_service.application.engine import RetrievalConfig, RetrievalEngine
from retrieval_service.application.explain import explain_hit, temporal_facts
from retrieval_service.application.filters import applied_filters
from retrieval_service.application.interfaces import (
    SearchHit,
    SearchQuery,
    reciprocal_rank_fusion,
)
from retrieval_service.application.query import QueryPreprocessor
from retrieval_service.application.reranking import (
    CrossEncoderReranker,
    LexicalReranker,
    NoOpReranker,
    build_reranker,
)

DOC_A = UUID("00000000-0000-0000-0000-00000000000a")
DOC_B = UUID("00000000-0000-0000-0000-00000000000b")


def hit(
    index: int,
    *,
    document_id: UUID = DOC_A,
    content: str | None = None,
    score: float = 1.0,
    dense: float | None = None,
    sparse: float | None = None,
) -> SearchHit:
    return SearchHit(
        chunk_id=UUID(int=index + 1),
        document_id=document_id,
        document_title=f"doc-{document_id.int % 100}",
        content=content or f"chunk content number {index}",
        ordinal=index,
        score=score,
        dense_score=dense,
        sparse_score=sparse,
    )


# ---------------------------------------------------------------------- query
def test_query_preprocessing_normalizes_and_extracts_terms() -> None:
    prepared = QueryPreprocessor().prepare('  What is "retention policy" for SKU-4471?  ')
    assert prepared.normalized == 'What is "retention policy" for SKU-4471?'
    assert prepared.terms[:3] == ("retention", "policy", "sku-4471")
    assert prepared.phrases == ("retention policy",)
    assert "what" not in prepared.terms


def test_empty_query_is_rejected() -> None:
    with pytest.raises(ValidationError):
        QueryPreprocessor().prepare("   ")


def test_query_length_is_bounded() -> None:
    prepared = QueryPreprocessor(max_chars=20).prepare("word " * 50)
    assert len(prepared.normalized) == 20


def test_multi_query_expansion_is_bounded_and_keeps_the_original() -> None:
    preprocessor = QueryPreprocessor(max_queries=3)
    prepared = preprocessor.prepare(
        "How long are customer documents retained and what is the backup schedule?"
    )
    queries = preprocessor.build_queries(prepared, expand=True)
    assert queries[0] == prepared.normalized
    assert len(queries) <= 3
    assert len(queries) >= 2
    assert len(set(queries)) == len(queries)
    assert preprocessor.build_queries(prepared, expand=False) == [prepared.normalized]


# ----------------------------------------------------------------------- BM25
def test_tokenizer_preserves_identifiers_and_codes() -> None:
    assert "sku-4471" in tokenize("Error SKU-4471 failed at v1.2.3")
    assert "v1.2.3" in tokenize("release v1.2.3")
    assert "err_conn_7781" in tokenize("code is ERR_CONN_7781. Restart now")
    assert "gateway" in tokenize("Restart the gateway.")


def test_bm25_scores_matching_documents_higher() -> None:
    scorer = Bm25Scorer()
    tokens = [
        tokenize("Retention policy keeps documents for 365 days"),
        tokenize("Backups run every six hours"),
        tokenize("Access control uses roles and permissions"),
    ]
    scores = scorer.score_corpus(["retention", "documents"], tokens)
    assert scores[0] > scores[1]
    assert scores[0] > scores[2]


def test_bm25_handles_empty_input() -> None:
    scorer = Bm25Scorer()
    assert scorer.score_corpus([], [["a"]]) == [0.0]
    assert scorer.score_corpus(["a"], []) == []


def test_phrase_and_term_matching_are_literal() -> None:
    text = "Audit events are retained for 730 days."
    assert matched_terms(["audit", "missing"], text) == ["audit"]
    assert matched_phrases(["audit events"], text) == ["audit events"]
    assert matched_phrases(["events audit"], text) == []
    assert extract_phrases('error "disk full" appeared') == ["disk full"]


def test_bm25_parameters_are_validated() -> None:
    with pytest.raises(ValueError):
        Bm25Scorer(k1=0)
    with pytest.raises(ValueError):
        Bm25Scorer(b=2)


# ------------------------------------------------------------------------ RRF
def test_weighted_rrf_boosts_the_heavier_list() -> None:
    dense = [hit(1, dense=0.9), hit(2, dense=0.8)]
    lexical = [hit(3, sparse=4.0), hit(2, sparse=3.0)]
    balanced = reciprocal_rank_fusion([dense, lexical], k=60)
    lexical_heavy = reciprocal_rank_fusion([dense, lexical], k=60, weights=[0.1, 3.0])
    # The chunk in both lists still wins, but the lexical-only chunk gains on the
    # dense-only one, which is exactly what weighting should do.
    assert balanced[0].chunk_id == hit(2).chunk_id
    balanced_scores = {item.chunk_id: item.score for item in balanced}
    weighted_scores = {item.chunk_id: item.score for item in lexical_heavy}
    assert weighted_scores[hit(3).chunk_id] > balanced_scores[hit(3).chunk_id]
    assert weighted_scores[hit(1).chunk_id] < balanced_scores[hit(1).chunk_id]
    assert lexical_heavy[1].chunk_id == hit(3).chunk_id
    assert lexical_heavy[-1].chunk_id == hit(1).chunk_id


def test_rrf_handles_missing_documents_and_validates_input() -> None:
    shared = hit(1)
    fused = reciprocal_rank_fusion([[shared], []], k=60)
    assert len(fused) == 1
    assert fused[0].chunk_id == shared.chunk_id
    assert fused[0].rrf_score == pytest.approx(1 / 61, rel=1e-3)
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([[shared]], k=0)
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([[shared]], weights=[1.0, 2.0])


# ---------------------------------------------------------------- diversification
def test_diversification_caps_per_document_and_fills_slots() -> None:
    hits = [
        hit(0, document_id=DOC_A),
        hit(1, document_id=DOC_A),
        hit(2, document_id=DOC_A),
        hit(3, document_id=DOC_B),
    ]
    diversified = diversify_hits(hits, max_per_document=1, limit=3)
    documents = [item.document_id for item in diversified]
    assert documents == [DOC_A, DOC_B, DOC_A]


def test_duplicate_content_and_grouping() -> None:
    first = hit(1, content="  Same   text  here ")
    second = hit(2, content="same text here")
    other = hit(3, content="different")
    unique = deduplicate_content([first, second, other])
    assert [item.chunk_id for item in unique] == [first.chunk_id, other.chunk_id]
    grouped = group_by_document([first, other, second])
    assert list(grouped) == [DOC_A]
    assert len(grouped[DOC_A]) == 3
    assert content_fingerprint("A  b") == "a b"


# --------------------------------------------------------------------- filters
def test_filter_validation_rejects_bad_values() -> None:
    with pytest.raises(ValueError):
        RetrievalFilters(uploaded_after="not-a-date")
    with pytest.raises(ValueError):
        RetrievalFilters(version_policy="specific")
    with pytest.raises(ValueError):
        RetrievalFilters(document_version=2)
    with pytest.raises(ValueError):
        RetrievalFilters(page_numbers=[0])
    with pytest.raises(ValueError):
        RetrievalFilters(custom={"k" * 65: "v"})


def test_applied_filters_reports_only_set_values() -> None:
    filters = RetrievalFilters(page_numbers=[2])
    payload = applied_filters(filters)
    assert payload["page_numbers"] == [2]
    assert "author" not in payload


def test_search_request_rejects_unknown_fields_and_bad_limits() -> None:
    with pytest.raises(ValueError):
        SearchRequest(query="ok", unknown=True)  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        SearchRequest(query="ok", top_k=51)
    with pytest.raises(ValueError):
        SearchRequest(query="ok", strategy="magic")  # type: ignore[arg-type]


# ------------------------------------------------------------------- reranking
async def test_lexical_reranker_keeps_scores_and_sets_rerank_score() -> None:
    hits = [hit(1, content="retention policy", score=0.02), hit(2, content="unrelated")]
    reranked = await LexicalReranker(threshold=0.0).rerank(
        "retention policy", hits, top_k=2
    )
    assert reranked[0].chunk_id == hits[0].chunk_id
    assert reranked[0].rerank_score is not None
    assert reranked[0].score == 0.02, "the fused score must be preserved"


async def test_noop_reranker_keeps_order() -> None:
    hits = [hit(1), hit(2)]
    assert await NoOpReranker().rerank("q", hits, top_k=2) == hits


def test_cross_encoder_reranker_is_optional_and_degrades() -> None:
    reranker = CrossEncoderReranker()
    assert reranker.name == "cross_encoder"
    if not reranker.available:
        assert reranker.available is False
    with pytest.raises(ValueError):
        build_reranker("magic")


def test_reranker_factory_modes() -> None:
    assert isinstance(build_reranker("none"), NoOpReranker)
    assert isinstance(build_reranker("lexical"), LexicalReranker)
    assert isinstance(build_reranker("cross_encoder"), CrossEncoderReranker)


# ---------------------------------------------------------------- explainability
def test_explanation_uses_only_real_scores() -> None:
    sample = hit(1, dense=0.42, sparse=3.1, score=0.03).with_scores(rrf_score=0.03)
    explanation = explain_hit(sample, rank=1, strategy="hybrid", reranked=False)
    assert explanation["dense_score"] == 0.42
    assert explanation["lexical_score"] == 3.1
    assert explanation["rrf_score"] == 0.03
    assert explanation["rerank_score"] is None
    assert "cosine similarity 0.420" in explanation["reason"]
    assert "BM25 score 3.100" in explanation["reason"]


def test_temporal_facts_do_not_invent_content_dates() -> None:
    facts = temporal_facts(hit(1))
    assert facts["content_dates"] == []
    assert facts["uploaded_at"] is None
    assert "not extracted" in facts["note"]


# ----------------------------------------------------------------------- engine
class FakeRetriever:
    def __init__(self, name: str, hits: Sequence[SearchHit], *, fail: bool = False) -> None:
        self.name = name
        self._hits = list(hits)
        self._fail = fail
        self.calls = 0

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        self.calls += 1
        if self._fail:
            raise ProviderUnavailableError("retriever is down")
        return self._hits[:limit]


class BrokenReranker:
    name = "broken"
    available = False

    async def rerank(self, query: str, hits: list[SearchHit], *, top_k: int):
        raise ProviderUnavailableError("reranker is down")


def _engine(dense: FakeRetriever, lexical: FakeRetriever, **kwargs: Any) -> RetrievalEngine:
    return RetrievalEngine(
        cast(Any, object()), dense, lexical, config=RetrievalConfig(**kwargs)
    )


async def test_engine_hybrid_fuses_and_deduplicates() -> None:
    shared = hit(2, content="shared evidence", dense=0.7, sparse=2.0)
    engine = _engine(
        FakeRetriever("dense", [hit(1, dense=0.9), shared]),
        FakeRetriever("lexical", [shared, hit(3, sparse=1.5)]),
    )
    response = await engine.search(
        query="evidence",
        organization_id=DOC_A,
        workspace_id=DOC_B,
        top_k=3,
        strategy="hybrid",
    )
    ids = [result.chunk_id for result in response.results]
    assert len(ids) == len(set(ids))
    assert shared.chunk_id in ids
    assert response.strategy == "hybrid"
    assert response.results[0].dense_score is not None or response.results[0].sparse_score
    assert response.candidate_counts["fused"] >= 1
    assert response.timings.total_ms >= 0


async def test_engine_reranker_failure_keeps_fused_results() -> None:
    engine = RetrievalEngine(
        cast(Any, object()),
        FakeRetriever("dense", [hit(1), hit(2)]),
        FakeRetriever("lexical", []),
        reranker=BrokenReranker(),  # type: ignore[arg-type]
    )
    response = await engine.search(
        query="anything",
        organization_id=DOC_A,
        workspace_id=DOC_B,
        strategy="semantic_only",
        rerank=True,
    )
    assert response.results
    assert response.reranked is False
    assert any("reranker_unavailable" in warning for warning in response.warnings)


async def test_engine_degrades_when_one_backend_fails() -> None:
    engine = _engine(
        FakeRetriever("dense", [], fail=True),
        FakeRetriever("lexical", [hit(1, sparse=2.0)]),
    )
    response = await engine.search(
        query="anything",
        organization_id=DOC_A,
        workspace_id=DOC_B,
        strategy="hybrid",
    )
    assert response.results
    assert any("dense_retrieval_failed" in warning for warning in response.warnings)


async def test_engine_multi_query_runs_each_query() -> None:
    dense = FakeRetriever("dense", [hit(1, dense=0.5)])
    lexical = FakeRetriever("lexical", [hit(2, sparse=1.0)])
    engine = _engine(dense, lexical)
    response = await engine.search(
        query="retention policy and backup schedule",
        organization_id=DOC_A,
        workspace_id=DOC_B,
        multi_query=True,
    )
    assert len(response.queries) >= 2
    assert dense.calls >= 2
    assert lexical.calls >= 2


async def test_engine_rejects_an_unknown_strategy() -> None:
    engine = _engine(FakeRetriever("dense", []), FakeRetriever("lexical", []))
    with pytest.raises(ValidationError):
        await engine.search(
            query="x",
            organization_id=DOC_A,
            workspace_id=DOC_B,
            strategy="fuzzy",
        )
