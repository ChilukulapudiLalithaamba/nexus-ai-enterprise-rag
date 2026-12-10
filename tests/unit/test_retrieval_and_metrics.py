"""RRF fusion and evaluation metric unit tests."""

from __future__ import annotations

import pytest
from evaluation_service.application import metrics
from nexus_common.ids import new_uuid
from retrieval_service.application.interfaces import SearchHit, reciprocal_rank_fusion


def hit(ordinal: int, *, score: float = 1.0, dense: float | None = None, sparse: float | None = None) -> SearchHit:
    return SearchHit(
        chunk_id=new_uuid(),
        document_id=new_uuid(),
        document_title=f"doc-{ordinal}",
        content=f"content {ordinal}",
        ordinal=ordinal,
        score=score,
        dense_score=dense,
        sparse_score=sparse,
    )


def test_rrf_ranks_items_found_by_both_retrievers_first() -> None:
    shared = hit(1)
    dense_only = hit(2)
    sparse_only = hit(3)
    fused = reciprocal_rank_fusion([[shared, dense_only], [shared, sparse_only]], k=60)
    assert fused[0].chunk_id == shared.chunk_id
    assert fused[0].score > fused[1].score
    assert {item.chunk_id for item in fused} == {shared.chunk_id, dense_only.chunk_id, sparse_only.chunk_id}


def test_rrf_keeps_strategy_scores_from_both_lists() -> None:
    shared = hit(1)
    fused = reciprocal_rank_fusion(
        [[shared.with_scores(dense_score=0.9)], [shared.with_scores(sparse_score=0.4)]], k=60
    )
    assert len(fused) == 1
    assert fused[0].dense_score == 0.9
    assert fused[0].sparse_score == 0.4


def test_rrf_top_k_and_invalid_k() -> None:
    hits = [hit(index) for index in range(5)]
    assert len(reciprocal_rank_fusion([hits], k=60, top_k=2)) == 2
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([hits], k=0)


def test_recall_and_precision_at_k() -> None:
    retrieved = ["a", "b", "c", "d"]
    relevant = ["c", "d", "e"]
    assert metrics.recall_at_k(retrieved, relevant, 3) == pytest.approx(1 / 3)
    assert metrics.recall_at_k(retrieved, relevant, 4) == pytest.approx(2 / 3)
    assert metrics.precision_at_k(retrieved, relevant, 4) == pytest.approx(0.5)
    assert metrics.precision_at_k([], relevant, 5) == 0.0
    assert metrics.recall_at_k(retrieved, [], 3) == 0.0


def test_mrr_and_ndcg() -> None:
    assert metrics.mean_reciprocal_rank(["x", "y", "z"], ["y"]) == pytest.approx(0.5)
    assert metrics.mean_reciprocal_rank(["x"], ["y"]) == 0.0
    relevance = {"a": 2.0, "b": 1.0}
    assert metrics.ndcg_at_k(["a", "b"], relevance, 2) == pytest.approx(1.0)
    assert metrics.ndcg_at_k(["b", "a"], relevance, 2) < 1.0
    assert metrics.ndcg_at_k([], relevance, 3) == 0.0


def test_context_and_answer_quality_proxies() -> None:
    contexts = ["Retention is 365 days for customer documents.", "Backups run every six hours."]
    relevant_terms = ["retention", "customer", "documents"]
    assert metrics.context_precision(contexts, relevant_terms) == pytest.approx(0.5)
    assert metrics.context_recall(contexts, relevant_terms) == pytest.approx(1.0)
    assert metrics.faithfulness("Retention is 365 days.", contexts) > 0.9
    assert metrics.faithfulness("Completely unrelated words here.", contexts) == 0.0
    assert metrics.answer_relevancy("Retention is 365 days.", "How long is retention?") == pytest.approx(0.5)
    assert metrics.answer_relevancy("", "anything") == 0.0
