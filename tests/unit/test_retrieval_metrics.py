"""Unit tests for the retrieval metric formulas."""

from __future__ import annotations

import math

import pytest
from evaluation_service.application import metrics as M


def test_precision_uses_k_as_denominator() -> None:
    # Two relevant results at k=4 -> 2/4, not 2/2.
    assert M.precision_at_k(["a", "x", "b", "y"], ["a", "b"], 4) == pytest.approx(0.5)
    assert M.precision_at_k(["a"], ["a"], 4) == pytest.approx(0.25)


def test_recall_counts_unique_relevant_items() -> None:
    assert M.recall_at_k(["a", "b", "x"], ["a", "b", "c"], 3) == pytest.approx(2 / 3)
    assert M.recall_at_k([], ["a"], 5) == 0.0


def test_mrr_and_hit_rate() -> None:
    assert M.mean_reciprocal_rank(["x", "y", "a"], ["a"]) == pytest.approx(1 / 3)
    assert M.mean_reciprocal_rank(["x"], ["a"]) == 0.0
    assert M.hit_rate_at_k(["x", "a"], ["a"], 2) == 1.0
    assert M.hit_rate_at_k(["x", "a"], ["a"], 1) == 0.0


def test_average_precision_matches_hand_calculation() -> None:
    # Relevant at ranks 1 and 3: (1/1 + 2/3) / 2
    retrieved = ["a", "x", "b", "y"]
    relevance = {"a": 1.0, "b": 1.0}
    assert M.average_precision_at_k(retrieved, relevance, 4) == pytest.approx(
        (1.0 + 2 / 3) / 2
    )
    # Only the top two positions are considered: one hit at rank 1 -> 1/2.
    assert M.average_precision_at_k(retrieved, relevance, 2) == pytest.approx(0.5)


def test_ndcg_uses_graded_relevance() -> None:
    retrieved = ["a", "x", "b"]
    relevance = {"a": 3.0, "b": 1.0}
    dcg = 3.0 + 0.0 + 1.0 / math.log2(4)
    ideal = 3.0 + 1.0 / math.log2(3)
    assert M.ndcg_at_k(retrieved, relevance, 3) == pytest.approx(dcg / ideal)
    # Perfect order and reversed order must differ; grades must matter.
    assert M.ndcg_at_k(["b", "a"], relevance, 2) < M.ndcg_at_k(["a", "b"], relevance, 2)


def test_empty_result_set_scores_zero_not_perfect() -> None:
    assert M.precision_at_k([], ["a"], 5) == 0.0
    assert M.hit_rate_at_k([], ["a"], 5) == 0.0
    assert M.mean_reciprocal_rank([], ["a"]) == 0.0
    assert M.ndcg_at_k([], {"a": 3.0}, 5) == 0.0


def test_queries_without_relevance_are_undefined() -> None:
    result = M.evaluate_ranking(["a", "b"], {}, 5)
    assert result.precision is None
    assert result.recall is None
    assert result.mrr is None
    assert result.ndcg is None
    assert result.hit_rate is None
    assert result.average_precision is None
    assert M.mean_defined([None, None]) == 0.0
    assert M.mean_defined([1.0, None, 0.0]) == pytest.approx(0.5)


def test_evaluate_ranking_combines_metrics() -> None:
    result = M.evaluate_ranking(["x", "a", "b"], {"a": 3.0, "b": 1.0}, 3)
    assert result.precision == pytest.approx(2 / 3)
    assert result.recall == pytest.approx(1.0)
    assert result.hit_rate == 1.0
    assert result.mrr == pytest.approx(1 / 2)
    assert result.average_precision == pytest.approx((1 / 2 + 2 / 3) / 2)
    assert result.ndcg == pytest.approx(
        M.ndcg_at_k(["x", "a", "b"], {"a": 3.0, "b": 1.0}, 3)
    )


def test_invalid_k_is_rejected() -> None:
    with pytest.raises(ValueError):
        M.precision_at_k(["a"], ["a"], 0)
    with pytest.raises(ValueError):
        M.evaluate_ranking(["a"], {"a": 1.0}, 0)
