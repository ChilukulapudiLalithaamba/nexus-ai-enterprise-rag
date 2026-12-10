"""Model configuration objects.

The API gateway builds these from environment settings and hands them to
:mod:`nexus_ai_core.registry`. Business code never reads environment variables.
"""

from __future__ import annotations

from dataclasses import dataclass

SUPPORTED_LLM_PROVIDERS = ("extractive", "ollama", "openai_compatible")
SUPPORTED_EMBEDDING_PROVIDERS = ("hashing", "ollama", "sentence_transformers")


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "extractive"
    model: str = "extractive-baseline"
    temperature: float = 0.0
    max_tokens: int = 512
    base_url: str | None = None
    api_key: str | None = None
    timeout_seconds: float = 120.0

    def __post_init__(self) -> None:
        if self.provider not in SUPPORTED_LLM_PROVIDERS:
            raise ValueError(
                f"Unsupported LLM provider '{self.provider}'. "
                f"Supported: {', '.join(SUPPORTED_LLM_PROVIDERS)}"
            )
        if not 0.0 <= self.temperature <= 2.0:
            raise ValueError("temperature must be between 0.0 and 2.0")
        if self.max_tokens < 1:
            raise ValueError("max_tokens must be positive")


@dataclass(frozen=True)
class EmbeddingConfig:
    provider: str = "hashing"
    model: str = "hashing-lexical"
    dimensions: int = 384
    base_url: str | None = None
    timeout_seconds: float = 60.0

    def __post_init__(self) -> None:
        if self.provider not in SUPPORTED_EMBEDDING_PROVIDERS:
            raise ValueError(
                f"Unsupported embedding provider '{self.provider}'. "
                f"Supported: {', '.join(SUPPORTED_EMBEDDING_PROVIDERS)}"
            )
        if not 1 <= self.dimensions <= 4096:
            raise ValueError("dimensions must be between 1 and 4096")


__all__ = [
    "SUPPORTED_EMBEDDING_PROVIDERS",
    "SUPPORTED_LLM_PROVIDERS",
    "EmbeddingConfig",
    "LLMConfig",
]
