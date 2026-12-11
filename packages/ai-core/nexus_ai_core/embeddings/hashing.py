"""Deterministic feature-hashing embeddings (default, no model download).

Honest description: this is a **lexical** embedding. Tokens (unigrams and
bigrams) are hashed into a fixed-dimension vector with signed buckets and L2
normalised. It gives real cosine similarity for keyword overlap, which makes the
pipeline end-to-end runnable on a CPU-only laptop, but it does **not** capture
semantics the way a neural embedding model does.

Switch ``EMBEDDING_PROVIDER`` to ``ollama`` or ``sentence_transformers`` for
semantic embeddings.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from functools import lru_cache
from itertools import pairwise

from nexus_ai_core.embeddings.base import EmbeddingProvider

_TOKEN = re.compile(r"[a-z0-9]+")
MAX_FEATURES_PER_TEXT = 512


@lru_cache(maxsize=8192)
def _bucket(feature: str, dimensions: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    index = value % dimensions
    sign = 1.0 if (value >> 63) & 1 else -1.0
    return index, sign


class HashingEmbeddingProvider(EmbeddingProvider):
    """Signed feature hashing over word unigrams and bigrams."""

    name = "hashing"
    version = "1.0.0"
    is_remote = False
    max_batch_size = 256

    def __init__(self, model: str = "hashing-lexical", dimensions: int = 384) -> None:
        super().__init__(model=model, dimensions=dimensions)

    def _features(self, text: str) -> list[str]:
        tokens = _TOKEN.findall(text.lower())[:MAX_FEATURES_PER_TEXT]
        features = [f"u:{token}" for token in tokens]
        features.extend(f"b:{a}_{b}" for a, b in pairwise(tokens))
        return features

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for feature in self._features(text):
            index, sign = _bucket(feature, self.dimensions)
            vector[index] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            # Empty or punctuation-only text: return a stable unit vector so
            # cosine similarity stays defined and never returns NaN.
            vector[0] = 1.0
            return vector
        return [value / norm for value in vector]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._validate([self.embed(text) for text in texts])

    async def embed_query(self, text: str) -> list[float]:
        return self.embed(text)


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """Cosine similarity for two equal-length vectors (0.0 when either is empty)."""
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


__all__ = ["HashingEmbeddingProvider", "cosine_similarity"]
