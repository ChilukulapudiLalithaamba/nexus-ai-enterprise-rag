"""Provider-independent embedding interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import ClassVar

from nexus_ai_core.exceptions import EmbeddingDimensionError


class EmbeddingProvider(ABC):
    """Interface every embedding backend implements.

    ``name`` identifies the backend, ``version`` identifies the embedding
    configuration. A stored vector is only reusable when both the model name and
    the model version match, so bumping ``version`` forces a re-index.
    """

    name: ClassVar[str] = "base"
    version: ClassVar[str] = "1.0.0"
    is_remote: ClassVar[bool] = False
    max_batch_size: ClassVar[int] = 32

    def __init__(self, model: str, dimensions: int) -> None:
        if dimensions < 1:
            raise EmbeddingDimensionError("Embedding dimensions must be positive.")
        self.model = model
        self.dimensions = dimensions

    @abstractmethod
    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch of documents (may include a batching prefix)."""

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """Embed a search query."""

    def _validate(self, vectors: list[list[float]]) -> list[list[float]]:
        for vector in vectors:
            if len(vector) != self.dimensions:
                raise EmbeddingDimensionError(
                    f"Provider '{self.name}' returned {len(vector)} dimensions, "
                    f"expected {self.dimensions}.",
                    details={"provider": self.name, "expected": self.dimensions},
                )
        return vectors

    async def health(self) -> bool:
        return True

    async def list_models(self) -> list[str]:
        """Return the model names this backend can serve."""
        return [self.model]

    async def ensure_model(self) -> None:
        """Raise when the configured model is not available on the backend."""
        return None

    def describe(self) -> dict[str, object]:
        return {
            "provider": self.name,
            "model": self.model,
            "model_version": self.version,
            "dimensions": self.dimensions,
        }


__all__ = ["EmbeddingProvider"]
