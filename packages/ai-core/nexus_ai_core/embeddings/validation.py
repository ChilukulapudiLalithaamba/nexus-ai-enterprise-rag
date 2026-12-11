"""Validation of embedding input and output.

A model can return a vector with the wrong length, a ``NaN`` or an infinity
after a numerical problem. None of those may reach the database: pgvector and
cosine similarity both misbehave on them. Every vector is checked before it is
persisted.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from nexus_ai_core.embeddings.normalization import normalize_text
from nexus_ai_core.exceptions import EmbeddingDimensionError, InvalidEmbeddingError

MAX_DIMENSIONS = 4096


def validate_text(text: str, *, max_chars: int = 32_000) -> str:
    """Return normalized *text* or raise when it has no content."""
    if not isinstance(text, str):
        raise InvalidEmbeddingError("Embedding input must be a string.")
    normalized = normalize_text(text, max_chars=max_chars)
    if not normalized:
        raise InvalidEmbeddingError(
            "Empty text cannot be embedded.", details={"reason": "blank_text"}
        )
    return normalized


def validate_vector(
    vector: Sequence[float] | None,
    *,
    dimensions: int,
    source: str = "provider",
) -> list[float]:
    """Return *vector* as floats after length and finiteness checks."""
    if vector is None:
        raise InvalidEmbeddingError(
            "The embedding provider returned no vector.",
            details={"source": source},
        )
    if not isinstance(vector, (list, tuple)):
        raise InvalidEmbeddingError(
            "The embedding vector is not a sequence.",
            details={"source": source, "type": type(vector).__name__},
        )
    if len(vector) != dimensions:
        raise EmbeddingDimensionError(
            f"The embedding has {len(vector)} dimensions, expected {dimensions}.",
            details={"source": source, "expected": dimensions, "actual": len(vector)},
        )
    if len(vector) == 0:
        raise InvalidEmbeddingError(
            "The embedding vector is empty.", details={"source": source}
        )

    values: list[float] = []
    for position, value in enumerate(vector):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InvalidEmbeddingError(
                "The embedding vector contains a non-numeric value.",
                details={"source": source, "position": position},
            )
        numeric = float(value)
        if not math.isfinite(numeric):
            raise InvalidEmbeddingError(
                "The embedding vector contains NaN or infinity.",
                details={"source": source, "position": position},
            )
        values.append(numeric)
    return values


def validate_vectors(
    vectors: Sequence[Sequence[float]] | None,
    *,
    dimensions: int,
    expected_count: int,
    source: str = "provider",
) -> list[list[float]]:
    """Validate a returned batch and its cardinality."""
    if vectors is None:
        raise InvalidEmbeddingError(
            "The embedding provider returned no vectors.", details={"source": source}
        )
    if len(vectors) != expected_count:
        raise InvalidEmbeddingError(
            f"The provider returned {len(vectors)} vectors for {expected_count} texts.",
            details={"source": source, "expected": expected_count},
        )
    return [
        validate_vector(vector, dimensions=dimensions, source=source) for vector in vectors
    ]


__all__ = ["MAX_DIMENSIONS", "validate_text", "validate_vector", "validate_vectors"]
