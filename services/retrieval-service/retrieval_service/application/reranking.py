"""Reranking.

Three implementations share one protocol:

* ``NoOpReranker`` keeps the fused order.
* ``LexicalReranker`` blends query-term coverage with the fused score. It is
  deterministic, CPU-only and always available.
* ``CrossEncoderReranker`` scores query/chunk pairs with a local cross-encoder
  (default ``cross-encoder/ms-marco-MiniLM-L-6-v2``, about 90 MB). The model is
  loaded on first use and only when this mode is selected. When the optional
  dependency or the model is missing, search still works: the engine catches the
  failure, keeps the fused ranking and reports a warning.

Similarity scores stay on ``dense_score``/``sparse_score``; reranker output is
only ever written to ``rerank_score``.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
from typing import Any

from nexus_ai_core.exceptions import ProviderUnavailableError

from retrieval_service.application.interfaces import SearchHit

_WORD = re.compile(r"[a-z0-9][a-z0-9_.\-/]*")
_STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "in", "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "what", "when", "where", "which", "who", "why", "with"]
)

DEFAULT_CROSS_ENCODER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _terms(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS}


class NoOpReranker:
    name = "none"
    available = True

    async def rerank(self, query: str, hits: list[SearchHit], *, top_k: int) -> list[SearchHit]:
        return hits[:top_k]


class LexicalReranker:
    """Blend of query-term coverage and the original retrieval score."""

    name = "lexical_coverage"
    available = True

    def __init__(self, *, score_weight: float = 0.35, threshold: float | None = None) -> None:
        if not 0.0 <= score_weight <= 1.0:
            raise ValueError("score_weight must be between 0 and 1")
        self._score_weight = score_weight
        self._threshold = threshold

    async def rerank(self, query: str, hits: list[SearchHit], *, top_k: int) -> list[SearchHit]:
        query_terms = _terms(query)
        if not query_terms or not hits:
            return hits[:top_k]

        best_raw = max(hit.score for hit in hits) or 1.0
        rescored: list[SearchHit] = []
        for hit in hits:
            coverage = len(_terms(hit.content) & query_terms) / len(query_terms)
            raw = (hit.score / best_raw) if best_raw > 0 else 0.0
            blended = round(
                (1 - self._score_weight) * coverage + self._score_weight * raw, 6
            )
            if self._threshold is not None and blended < self._threshold:
                continue
            rescored.append(hit.with_scores(rerank_score=blended))

        rescored.sort(key=lambda item: (-(item.rerank_score or 0.0), -item.score))
        return rescored[:top_k]


class CrossEncoderReranker:
    """Local cross-encoder over ``(query, chunk)`` pairs, CPU by default."""

    name = "cross_encoder"

    def __init__(
        self,
        model: str = DEFAULT_CROSS_ENCODER_MODEL,
        *,
        device: str = "cpu",
        batch_size: int = 16,
        threshold: float | None = None,
        max_candidates: int = 50,
        max_chars_per_chunk: int = 2000,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        if max_candidates < 1:
            raise ValueError("max_candidates must be positive")
        self.model = model
        self.device = device
        self.batch_size = batch_size
        self.threshold = threshold
        self.max_candidates = max_candidates
        self.max_chars_per_chunk = max_chars_per_chunk
        self._model: Any | None = None
        self._lock = asyncio.Lock()

    @property
    def available(self) -> bool:
        """True when the optional dependency can be imported (no download yet)."""
        try:
            return importlib.util.find_spec("sentence_transformers") is not None
        except (ImportError, ValueError):  # pragma: no cover - defensive
            return False

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise ProviderUnavailableError(
                "sentence-transformers is not installed; reranking is unavailable.",
                details={"install": "pip install sentence-transformers"},
            ) from exc
        self._model = CrossEncoder(self.model, device=self.device)
        return self._model

    async def rerank(self, query: str, hits: list[SearchHit], *, top_k: int) -> list[SearchHit]:
        if not hits:
            return []
        candidates = hits[: self.max_candidates]
        pairs = [(query, hit.content[: self.max_chars_per_chunk]) for hit in candidates]
        async with self._lock:
            model = await asyncio.to_thread(self._load)
            raw_scores = await asyncio.to_thread(
                model.predict, pairs, batch_size=self.batch_size
            )

        rescored: list[SearchHit] = []
        for hit, raw in zip(candidates, raw_scores, strict=True):
            score = float(raw)
            if self.threshold is not None and score < self.threshold:
                continue
            rescored.append(hit.with_scores(rerank_score=round(score, 6)))

        rescored.sort(key=lambda item: (-(item.rerank_score or 0.0), -item.score))
        return rescored[:top_k]

    async def health(self) -> bool:
        return self.available


def build_reranker(
    mode: str = "none",
    *,
    model: str = DEFAULT_CROSS_ENCODER_MODEL,
    threshold: float | None = None,
    device: str = "cpu",
    batch_size: int = 16,
    max_candidates: int = 50,
) -> NoOpReranker | LexicalReranker | CrossEncoderReranker:
    """Create the configured reranker. Unknown modes are a configuration error."""
    normalized = str(mode).lower()
    if normalized in ("none", "off", ""):
        return NoOpReranker()
    if normalized in ("lexical", "lexical_coverage"):
        return LexicalReranker(threshold=threshold)
    if normalized in ("cross_encoder", "cross-encoder", "crossencoder"):
        return CrossEncoderReranker(
            model,
            device=device,
            batch_size=batch_size,
            threshold=threshold,
            max_candidates=max_candidates,
        )
    raise ValueError(f"unknown reranker mode: {mode}")


__all__ = [
    "DEFAULT_CROSS_ENCODER_MODEL",
    "CrossEncoderReranker",
    "LexicalReranker",
    "NoOpReranker",
    "build_reranker",
]
