"""Model configuration objects.

The API gateway builds these from environment settings and hands them to
:mod:`nexus_ai_core.registry`. Business code never reads environment variables.
"""

from __future__ import annotations

from dataclasses import dataclass

SUPPORTED_LLM_PROVIDERS = ("extractive", "ollama", "openai_compatible")
SUPPORTED_EMBEDDING_PROVIDERS = ("hashing", "ollama", "sentence_transformers")


@dataclass(frozen=True)
class EmbeddingModelSpec:
    """What the platform knows about one embedding model before it loads it."""

    model: str
    provider: str
    dimensions: int
    size_hint: str
    license: str
    notes: str


#: Models the platform has been checked against. A model that is not listed
#: still works, but its dimension must be declared explicitly.
KNOWN_EMBEDDING_MODELS: dict[str, EmbeddingModelSpec] = {
    "hashing-lexical": EmbeddingModelSpec(
        model="hashing-lexical",
        provider="hashing",
        dimensions=384,
        size_hint="0 MB (no download)",
        license="project code",
        notes="Deterministic lexical baseline; no semantics, no download.",
    ),
    "sentence-transformers/all-MiniLM-L6-v2": EmbeddingModelSpec(
        model="sentence-transformers/all-MiniLM-L6-v2",
        provider="sentence_transformers",
        dimensions=384,
        size_hint="about 90 MB",
        license="Apache-2.0",
        notes="Fast CPU model; strong default for English on a laptop.",
    ),
    "BAAI/bge-small-en-v1.5": EmbeddingModelSpec(
        model="BAAI/bge-small-en-v1.5",
        provider="sentence_transformers",
        dimensions=384,
        size_hint="about 130 MB",
        license="MIT",
        notes="Small retrieval-tuned model; good English quality per CPU second.",
    ),
    "nomic-embed-text": EmbeddingModelSpec(
        model="nomic-embed-text",
        provider="ollama",
        dimensions=768,
        size_hint="about 270 MB",
        license="Apache-2.0",
        notes="Needs a 768-dimension vector column; not compatible with vector(384).",
    ),
}


def model_spec(model: str) -> EmbeddingModelSpec | None:
    """Return what is known about *model*, or ``None`` for an unknown model."""
    return KNOWN_EMBEDDING_MODELS.get(model)


def model_dimensions(model: str, fallback: int) -> int:
    """Return the declared dimension of *model*, else *fallback*."""
    spec = model_spec(model)
    return spec.dimensions if spec else fallback


@dataclass(frozen=True)
class LLMModelSpec:
    """What the platform knows about one chat model before it is loaded."""

    model: str
    provider: str
    size_hint: str
    context_window: int | None
    license: str
    notes: str


#: CPU-friendly Ollama models. Not exhaustive; unlisted models still work.
KNOWN_LLM_MODELS: dict[str, LLMModelSpec] = {
    "llama3.2:1b": LLMModelSpec(
        model="llama3.2:1b",
        provider="ollama",
        size_hint="about 1.3 GB download",
        context_window=131_072,
        license="Llama 3.2 Community License",
        notes="Fastest small option; weaker reasoning. Good for smoke tests.",
    ),
    "llama3.2:3b": LLMModelSpec(
        model="llama3.2:3b",
        provider="ollama",
        size_hint="about 2.0 GB download",
        context_window=131_072,
        license="Llama 3.2 Community License",
        notes="Recommended default for a 16 GB CPU laptop.",
    ),
    "qwen2.5:3b": LLMModelSpec(
        model="qwen2.5:3b",
        provider="ollama",
        size_hint="about 1.9 GB download",
        context_window=32_768,
        license="Apache-2.0",
        notes="Strong instruction following for its size; good citations.",
    ),
    "phi3:mini": LLMModelSpec(
        model="phi3:mini",
        provider="ollama",
        size_hint="about 2.2 GB download",
        context_window=4_096,
        license="MIT",
        notes="Small context window; keep context tokens low.",
    ),
    "mistral:7b-instruct-q4_0": LLMModelSpec(
        model="mistral:7b-instruct-q4_0",
        provider="ollama",
        size_hint="about 4.1 GB download",
        context_window=32_768,
        license="Apache-2.0",
        notes="Better answers, slower on CPU; needs about 8 GB free RAM.",
    ),
}


def llm_model_spec(model: str) -> LLMModelSpec | None:
    return KNOWN_LLM_MODELS.get(model)


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "extractive"
    model: str = "extractive-baseline"
    temperature: float = 0.0
    max_tokens: int = 512
    base_url: str | None = None
    api_key: str | None = None
    timeout_seconds: float = 120.0
    connect_timeout_seconds: float = 5.0
    max_attempts: int = 2
    retry_backoff_seconds: float = 0.5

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
        if self.connect_timeout_seconds <= 0 or self.timeout_seconds <= 0:
            raise ValueError("timeouts must be positive")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must not be negative")


@dataclass(frozen=True)
class EmbeddingConfig:
    provider: str = "hashing"
    model: str = "hashing-lexical"
    dimensions: int = 384
    base_url: str | None = None
    timeout_seconds: float = 60.0
    batch_size: int = 32
    max_attempts: int = 3

    def __post_init__(self) -> None:
        if self.provider not in SUPPORTED_EMBEDDING_PROVIDERS:
            raise ValueError(
                f"Unsupported embedding provider '{self.provider}'. "
                f"Supported: {', '.join(SUPPORTED_EMBEDDING_PROVIDERS)}"
            )
        if not 1 <= self.dimensions <= 4096:
            raise ValueError("dimensions must be between 1 and 4096")
        spec = model_spec(self.model)
        if spec is not None and spec.dimensions != self.dimensions:
            raise ValueError(
                f"Model '{self.model}' produces {spec.dimensions} dimensions, "
                f"but {self.dimensions} is configured. Set EMBEDDING_DIMENSIONS to "
                f"{spec.dimensions} and migrate the vector column."
            )
        if self.batch_size < 1:
            raise ValueError("batch_size must be positive")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be positive")


__all__ = [
    "KNOWN_EMBEDDING_MODELS",
    "KNOWN_LLM_MODELS",
    "SUPPORTED_EMBEDDING_PROVIDERS",
    "SUPPORTED_LLM_PROVIDERS",
    "EmbeddingConfig",
    "EmbeddingModelSpec",
    "LLMConfig",
    "LLMModelSpec",
    "llm_model_spec",
    "model_dimensions",
    "model_spec",
]
