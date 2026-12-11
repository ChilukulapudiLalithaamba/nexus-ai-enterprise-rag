"""Provider-independent AI core: LLM, embeddings, token counting, errors."""

from nexus_ai_core.config import (
    KNOWN_EMBEDDING_MODELS,
    SUPPORTED_EMBEDDING_PROVIDERS,
    SUPPORTED_LLM_PROVIDERS,
    EmbeddingConfig,
    EmbeddingModelSpec,
    LLMConfig,
    model_dimensions,
    model_spec,
)
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.batching import BatchConfig, EmbeddingBatcher, EmbeddingBatchResult
from nexus_ai_core.embeddings.hashing import HashingEmbeddingProvider, cosine_similarity
from nexus_ai_core.embeddings.normalization import content_checksum, normalize_text
from nexus_ai_core.embeddings.ollama import OllamaEmbeddingProvider
from nexus_ai_core.embeddings.sentence_transformers import (
    SentenceTransformerEmbeddingProvider,
)
from nexus_ai_core.exceptions import (
    AICoreError,
    ContextOverflowError,
    EmbeddingDimensionError,
    InvalidEmbeddingError,
    ModelNotFoundError,
    ProviderConfigurationError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_ai_core.providers.base import ChatMessage, LLMProvider, LLMResponse, Usage
from nexus_ai_core.providers.extractive import INSUFFICIENT_CONTEXT, ExtractiveGroundedProvider
from nexus_ai_core.providers.ollama import OllamaLLMProvider
from nexus_ai_core.providers.openai_compatible import OpenAICompatibleProvider
from nexus_ai_core.registry import build_embedding_provider, build_llm_provider
from nexus_ai_core.tokens import DEFAULT_TOKEN_COUNTER, TokenCounter, count_tokens

__all__ = [
    "DEFAULT_TOKEN_COUNTER",
    "INSUFFICIENT_CONTEXT",
    "KNOWN_EMBEDDING_MODELS",
    "SUPPORTED_EMBEDDING_PROVIDERS",
    "SUPPORTED_LLM_PROVIDERS",
    "AICoreError",
    "BatchConfig",
    "ChatMessage",
    "ContextOverflowError",
    "EmbeddingBatchResult",
    "EmbeddingBatcher",
    "EmbeddingConfig",
    "EmbeddingDimensionError",
    "EmbeddingModelSpec",
    "EmbeddingProvider",
    "ExtractiveGroundedProvider",
    "HashingEmbeddingProvider",
    "InvalidEmbeddingError",
    "LLMConfig",
    "LLMProvider",
    "LLMResponse",
    "ModelNotFoundError",
    "OllamaEmbeddingProvider",
    "OllamaLLMProvider",
    "OpenAICompatibleProvider",
    "ProviderConfigurationError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
    "SentenceTransformerEmbeddingProvider",
    "TokenCounter",
    "Usage",
    "build_embedding_provider",
    "build_llm_provider",
    "content_checksum",
    "cosine_similarity",
    "count_tokens",
    "model_dimensions",
    "model_spec",
    "normalize_text",
]
