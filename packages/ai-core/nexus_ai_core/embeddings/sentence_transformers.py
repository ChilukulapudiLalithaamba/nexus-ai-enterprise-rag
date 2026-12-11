"""Optional local neural embeddings through ``sentence-transformers``.

There is **no download on import** and no download at startup. The model is
loaded the first time an embedding is requested, and only when
``EMBEDDING_PROVIDER=sentence_transformers``. Install the extra first:

    pip install sentence-transformers

A small model such as ``all-MiniLM-L6-v2`` (~90 MB, 384 dimensions) runs on CPU
and is a good fit for a 16 GB laptop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.exceptions import ProviderUnavailableError


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    name = "sentence_transformers"
    version = "1.0.0"
    is_remote = False
    max_batch_size = 64

    def __init__(
        self,
        model: str = "sentence-transformers/all-MiniLM-L6-v2",
        *,
        dimensions: int = 384,
        device: str = "cpu",
    ) -> None:
        super().__init__(model=model, dimensions=dimensions)
        self.device = device
        self._model: Any | None = None
        self._lock = asyncio.Lock()

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ProviderUnavailableError(
                "sentence-transformers is not installed.",
                details={"install": "pip install sentence-transformers"},
            ) from exc
        self._model = SentenceTransformer(self.model, device=self.device)
        return self._model

    async def _encode(self, texts: Sequence[str]) -> list[list[float]]:
        async with self._lock:
            model = await asyncio.to_thread(self._load)
            vectors = await asyncio.to_thread(
                model.encode,
                list(texts),
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
        return [[float(value) for value in vector] for vector in vectors]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._validate(await self._encode(texts))

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self._encode([text])
        return vectors[0]

    async def ensure_model(self) -> None:
        """Load the model once, so a missing extra fails before a batch starts."""
        await asyncio.to_thread(self._load)

    async def health(self) -> bool:
        """True when the optional dependency is importable (no model download)."""
        try:
            import importlib.util

            return importlib.util.find_spec("sentence_transformers") is not None
        except (ImportError, ValueError):  # pragma: no cover - defensive
            return False


__all__ = ["SentenceTransformerEmbeddingProvider"]
