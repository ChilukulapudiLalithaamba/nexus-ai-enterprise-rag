"""Batched, retried, validated embedding generation.

Every producer of embeddings goes through :class:`EmbeddingBatcher`: ingestion,
re-indexing and the embedding jobs. It owns the rules that must not differ
between callers:

* text is normalized before it is sent,
* blank text is rejected, not embedded,
* a batch never exceeds the configured size,
* transient provider errors are retried with exponential backoff,
* each returned vector is checked for length and finiteness.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.validation import validate_text, validate_vectors
from nexus_ai_core.exceptions import ProviderTimeoutError, ProviderUnavailableError

#: Errors that a retry can fix (network hiccup, provider restart).
RETRYABLE_ERRORS: tuple[type[BaseException], ...] = (
    ProviderUnavailableError,
    ProviderTimeoutError,
)

SleepCallable = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class BatchConfig:
    """Sizing and retry policy for one embedding pass."""

    batch_size: int = 32
    max_attempts: int = 3
    backoff_seconds: float = 0.25
    max_chars: int = 32_000

    def __post_init__(self) -> None:
        if self.batch_size < 1:
            raise ValueError("batch_size must be positive")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        if self.backoff_seconds < 0:
            raise ValueError("backoff_seconds must not be negative")
        if self.max_chars < 1:
            raise ValueError("max_chars must be positive")


@dataclass(frozen=True)
class EmbeddingBatchResult:
    """The vectors plus the facts an operator needs to trace the run."""

    vectors: list[list[float]]
    batch_count: int
    retries: int
    duration_ms: float
    provider: str
    model: str
    model_version: str
    dimension: int

    def __len__(self) -> int:
        return len(self.vectors)

    def as_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "model": self.model,
            "model_version": self.model_version,
            "dimension": self.dimension,
            "vectors": len(self.vectors),
            "batches": self.batch_count,
            "retries": self.retries,
            "duration_ms": self.duration_ms,
        }


class EmbeddingBatcher:
    """Turns text into checked vectors, batch by batch."""

    def __init__(
        self,
        provider: EmbeddingProvider,
        *,
        config: BatchConfig | None = None,
        sleep: SleepCallable = asyncio.sleep,
    ) -> None:
        self._provider = provider
        self._config = config or BatchConfig()
        self._sleep = sleep

    @property
    def provider(self) -> EmbeddingProvider:
        return self._provider

    @property
    def config(self) -> BatchConfig:
        return self._config

    async def embed(self, texts: Sequence[str]) -> EmbeddingBatchResult:
        """Embed *texts* in order; the result has the same length as the input."""
        started = time.perf_counter()
        normalized = [validate_text(text, max_chars=self._config.max_chars) for text in texts]
        if not normalized:
            return EmbeddingBatchResult(
                vectors=[],
                batch_count=0,
                retries=0,
                duration_ms=0.0,
                provider=self._provider.name,
                model=self._provider.model,
                model_version=self._provider.version,
                dimension=self._provider.dimensions,
            )

        vectors: list[list[float]] = []
        batches = 0
        retries = 0
        for start in range(0, len(normalized), self._config.batch_size):
            batch = normalized[start : start + self._config.batch_size]
            batch_vectors, batch_retries = await self._embed_batch(batch)
            vectors.extend(batch_vectors)
            batches += 1
            retries += batch_retries

        checked = validate_vectors(
            vectors,
            dimensions=self._provider.dimensions,
            expected_count=len(normalized),
            source=self._provider.name,
        )
        return EmbeddingBatchResult(
            vectors=checked,
            batch_count=batches,
            retries=retries,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            provider=self._provider.name,
            model=self._provider.model,
            model_version=self._provider.version,
            dimension=self._provider.dimensions,
        )

    async def _embed_batch(self, batch: list[str]) -> tuple[list[list[float]], int]:
        attempts = 0
        retries = 0
        while True:
            attempts += 1
            try:
                vectors = await self._provider.embed_documents(batch)
                return (
                    validate_vectors(
                        vectors,
                        dimensions=self._provider.dimensions,
                        expected_count=len(batch),
                        source=self._provider.name,
                    ),
                    retries,
                )
            except RETRYABLE_ERRORS:
                if attempts >= self._config.max_attempts:
                    raise
                retries += 1
                await self._sleep(self._config.backoff_seconds * (2 ** (attempts - 1)))


__all__ = [
    "RETRYABLE_ERRORS",
    "BatchConfig",
    "EmbeddingBatchResult",
    "EmbeddingBatcher",
]
