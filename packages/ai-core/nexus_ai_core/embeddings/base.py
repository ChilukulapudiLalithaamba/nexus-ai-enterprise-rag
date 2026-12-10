"""Provider-independent embedding interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import ClassVar

from nexus_ai_core.exceptions import EmbeddingDimensionError


class EmbeddingProvider(ABC):
    """Interface every embedding backend implements."""

    name: ClassVar[str] = "base"
    is_remote: ClassVar[bool] = False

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

    def describe(self) -> dict[str, object]:
        return {"provider": self.name, "model": self.model, "dimensions": self.dimensions}


__all__ = ["EmbeddingProvider"]
