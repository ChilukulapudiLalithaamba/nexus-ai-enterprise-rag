"""Evaluation metrics.

Retrieval metrics are exact implementations over ranked id lists. Answer-quality
metrics are transparent lexical heuristics — they are **not** RAGAS and their
values are not comparable to RAGAS numbers. See
docs/architecture/evaluation.md for the status of each metric.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "how", "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were", "what", "when", "where", "which", "who", "why", "will", "with"]
)


def _terms(text: str) -> set[str]:
    return {
        word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS and len(word) > 2
    }


@dataclass(frozen=True)
class RankingMetrics:
    """All ranking metrics for one query.

    ``None`` means the metric is undefined for this case (for example a query
    with no labelled relevant item). Undefined values are skipped when averages
    are computed instead of being counted as zero.
    """

    precision: float | None
    recall: float | None
    mrr: float | None
    ndcg: float | None
    hit_rate: float | None
    average_precision: float | None


def hit_rate_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    """1.0 when at least one relevant item is in the top k, else 0.0."""
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant_set = set(relevant)
    if not relevant_set:
        return 0.0
    return 1.0 if relevant_set & set(retrieved[:k]) else 0.0


def average_precision_at_k(
    retrieved: list[str], relevance: dict[str, float], k: int
) -> float:
    """Mean of precision@i at every relevant hit, divided by min(|relevant|, k)."""
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant = {item for item, grade in relevance.items() if grade > 0}
    if not relevant:
        return 0.0
    hits = 0
    total = 0.0
    for rank, item in enumerate(retrieved[:k], start=1):
        if item in relevant:
            hits += 1
            total += hits / rank
    return total / min(len(relevant), k)


def evaluate_ranking(
    retrieved: list[str], relevance: dict[str, float], k: int
) -> RankingMetrics:
    """Compute every ranking metric with graded relevance in one place."""
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant_items = {item for item, grade in relevance.items() if grade > 0}
    found = relevant_items & set(retrieved[:k])
    if not relevant_items:
        return RankingMetrics(None, None, None, None, None, None)
    precision = len(found) / k
    recall = len(found) / len(relevant_items)
    mrr = mean_reciprocal_rank(retrieved, list(relevant_items))
    ndcg = ndcg_at_k(retrieved, relevance, k)
    return RankingMetrics(
        precision=precision,
        recall=recall,
        mrr=mrr,
        ndcg=ndcg,
        hit_rate=1.0 if found else 0.0,
        average_precision=average_precision_at_k(retrieved, relevance, k),
    )


def mean_defined(values: list[float | None]) -> float:
    """Average the defined values; return 0.0 when every value is undefined."""
    defined = [value for value in values if value is not None]
    return sum(defined) / len(defined) if defined else 0.0


def recall_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    """Share of relevant items that appear in the top-k results."""
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant_set = set(relevant)
    if not relevant_set:
        return 0.0
    return len(relevant_set & set(retrieved[:k])) / len(relevant_set)


def precision_at_k(retrieved: list[str], relevant: list[str], k: int) -> float:
    """Relevant results in the top k divided by k (P@K = hits / K)."""
    if k < 1:
        raise ValueError("k must be >= 1")
    relevant_set = set(relevant)
    return len([item for item in retrieved[:k] if item in relevant_set]) / k


def mean_reciprocal_rank(retrieved: list[str], relevant: list[str]) -> float:
    """1 / rank of the first relevant item (0.0 when none is found)."""
    relevant_set = set(relevant)
    if not relevant_set:
        return 0.0
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant_set:
            return 1.0 / rank
    return 0.0


def dcg(gains: list[float]) -> float:
    return sum(gain / math.log2(index + 2) for index, gain in enumerate(gains))


def ndcg_at_k(retrieved: list[str], relevance: dict[str, float], k: int) -> float:
    """Normalised discounted cumulative gain with graded relevance."""
    if k < 1:
        raise ValueError("k must be >= 1")
    if not relevance:
        return 0.0
    actual = dcg([relevance.get(item, 0.0) for item in retrieved[:k]])
    ideal = dcg(sorted(relevance.values(), reverse=True)[:k])
    return 0.0 if ideal == 0 else actual / ideal


def context_precision(retrieved_contexts: list[str], relevant_terms: list[str]) -> float:
    """Share of retrieved contexts that mention at least one relevant term."""
    if not retrieved_contexts:
        return 0.0
    wanted = {term.lower() for term in relevant_terms}
    useful = sum(
        1
        for context in retrieved_contexts
        if wanted & set(_WORD.findall(context.lower()))
    )
    return useful / len(retrieved_contexts)


def context_recall(retrieved_contexts: list[str], relevant_terms: list[str]) -> float:
    """Share of relevant terms that appear across the retrieved contexts."""
    wanted = {term.lower() for term in relevant_terms}
    if not wanted:
        return 0.0
    found: set[str] = set()
    for context in retrieved_contexts:
        found |= wanted & set(_WORD.findall(context.lower()))
    return len(found) / len(wanted)


def faithfulness(answer: str, contexts: list[str]) -> float:
    """Share of answer terms supported by the cited contexts (lexical proxy)."""
    answer_terms = _terms(answer)
    if not answer_terms:
        return 0.0
    context_terms: set[str] = set()
    for context in contexts:
        context_terms |= _terms(context)
    return len(answer_terms & context_terms) / len(answer_terms)


def answer_relevancy(answer: str, question: str) -> float:
    """Share of question terms the answer addresses (lexical proxy)."""
    question_terms = _terms(question)
    if not question_terms:
        return 0.0
    return len(question_terms & _terms(answer)) / len(question_terms)


ANSWER_QUALITY_DISCLAIMER = (
    "Answer-quality metrics are lexical heuristics over the answer and its cited "
    "contexts. They are not RAGAS scores."
)

__all__ = [
    "ANSWER_QUALITY_DISCLAIMER",
    "RankingMetrics",
    "answer_relevancy",
    "average_precision_at_k",
    "context_precision",
    "context_recall",
    "dcg",
    "evaluate_ranking",
    "faithfulness",
    "hit_rate_at_k",
    "mean_defined",
    "mean_reciprocal_rank",
    "ndcg_at_k",
    "precision_at_k",
    "recall_at_k",
]
