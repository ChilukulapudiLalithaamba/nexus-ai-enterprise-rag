"""Factories that turn configuration into provider instances."""

from __future__ import annotations

from nexus_ai_core.config import EmbeddingConfig, LLMConfig
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.hashing import HashingEmbeddingProvider
from nexus_ai_core.embeddings.ollama import OllamaEmbeddingProvider
from nexus_ai_core.embeddings.sentence_transformers import (
    SentenceTransformerEmbeddingProvider,
)
from nexus_ai_core.exceptions import ProviderConfigurationError
from nexus_ai_core.providers.base import LLMProvider
from nexus_ai_core.providers.extractive import ExtractiveGroundedProvider
from nexus_ai_core.providers.ollama import OllamaLLMProvider
from nexus_ai_core.providers.openai_compatible import OpenAICompatibleProvider


def build_llm_provider(config: LLMConfig) -> LLMProvider:
    """Create the configured chat provider."""
    if config.provider == "extractive":
        return ExtractiveGroundedProvider(model=config.model)
    if config.provider == "ollama":
        return OllamaLLMProvider(
            model=config.model,
            base_url=config.base_url or "http://localhost:11434",
            timeout_seconds=config.timeout_seconds,
            connect_timeout_seconds=config.connect_timeout_seconds,
            max_attempts=config.max_attempts,
            retry_backoff_seconds=config.retry_backoff_seconds,
        )
    if config.provider == "openai_compatible":
        if not config.base_url:
            raise ProviderConfigurationError(
                "LLM_BASE_URL is required when LLM_PROVIDER=openai_compatible."
            )
        return OpenAICompatibleProvider(
            model=config.model,
            base_url=config.base_url,
            api_key=config.api_key,
            timeout_seconds=config.timeout_seconds,
        )
    raise ProviderConfigurationError(f"Unsupported LLM provider: {config.provider}")


def build_embedding_provider(config: EmbeddingConfig) -> EmbeddingProvider:
    """Create the configured embedding provider."""
    if config.provider == "hashing":
        return HashingEmbeddingProvider(model=config.model, dimensions=config.dimensions)
    if config.provider == "ollama":
        return OllamaEmbeddingProvider(
            model=config.model,
            dimensions=config.dimensions,
            base_url=config.base_url or "http://localhost:11434",
            timeout_seconds=config.timeout_seconds,
        )
    if config.provider == "sentence_transformers":
        return SentenceTransformerEmbeddingProvider(
            model=config.model, dimensions=config.dimensions
        )
    raise ProviderConfigurationError(f"Unsupported embedding provider: {config.provider}")


__all__ = ["build_embedding_provider", "build_llm_provider"]
