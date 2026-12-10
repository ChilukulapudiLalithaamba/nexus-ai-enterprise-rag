"""Ollama embedding provider (e.g. ``nomic-embed-text``, 768 dimensions)."""

from __future__ import annotations

from collections.abc import Sequence

import httpx
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.exceptions import (
    EmbeddingDimensionError,
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


class OllamaEmbeddingProvider(EmbeddingProvider):
    name = "ollama"
    is_remote = True

    def __init__(
        self,
        model: str = "nomic-embed-text",
        *,
        dimensions: int = 768,
        base_url: str = "http://localhost:11434",
        timeout_seconds: float = 60.0,
    ) -> None:
        super().__init__(model=model, dimensions=dimensions)
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def _embed(self, text: str) -> list[float]:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=self.timeout_seconds
            ) as client:
                response = await client.post(
                    "/api/embeddings", json={"model": self.model, "prompt": text}
                )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Ollama did not respond in time.") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "Ollama is not reachable. Start it with `ollama serve`.",
                details={"base_url": self.base_url},
            ) from exc

        if response.status_code == 404:
            raise ModelNotFoundError(
                f"Embedding model '{self.model}' is not pulled in Ollama.",
                details={"hint": f"ollama pull {self.model}"},
            )
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                "Ollama returned an error.",
                details={"status_code": response.status_code, "body": response.text[:300]},
            )
        vector = response.json().get("embedding") or []
        if len(vector) != self.dimensions:
            raise EmbeddingDimensionError(
                f"Model '{self.model}' returned {len(vector)} dimensions, expected "
                f"{self.dimensions}. Set EMBEDDING_DIMENSIONS to match the model.",
                details={"model": self.model},
            )
        return [float(value) for value in vector]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._validate([await self._embed(text) for text in texts])

    async def embed_query(self, text: str) -> list[float]:
        return await self._embed(text)

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=3.0) as client:
                response = await client.get("/api/tags")
            return response.status_code == 200
        except httpx.HTTPError:
            return False


__all__ = ["OllamaEmbeddingProvider"]
