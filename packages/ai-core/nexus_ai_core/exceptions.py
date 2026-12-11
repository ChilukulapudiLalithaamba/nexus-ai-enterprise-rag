"""AI-specific exceptions."""

from __future__ import annotations

from nexus_common.exceptions import AppError, ServiceUnavailableError


class AICoreError(AppError):
    status_code = 500
    code = "ai_error"
    default_message = "The AI subsystem failed to complete the request."


class ProviderUnavailableError(ServiceUnavailableError):
    code = "ai_provider_unavailable"
    default_message = "The configured AI provider is not available."


class ProviderConfigurationError(AICoreError):
    code = "ai_provider_misconfigured"
    default_message = "The AI provider configuration is invalid."


class ModelNotFoundError(AICoreError):
    status_code = 424
    code = "ai_model_not_found"
    default_message = "The requested model is not available on the provider."


class ProviderTimeoutError(ServiceUnavailableError):
    code = "ai_provider_timeout"
    default_message = "The AI provider did not respond in time."


class ContextOverflowError(AICoreError):
    status_code = 422
    code = "ai_context_overflow"
    default_message = "The assembled context exceeds the model budget."


class EmbeddingDimensionError(AICoreError):
    status_code = 500
    code = "ai_embedding_dimension_mismatch"
    default_message = "The embedding dimension does not match the index."


class InvalidEmbeddingError(AICoreError):
    status_code = 422
    code = "ai_invalid_embedding"
    default_message = "The embedding input or output is invalid."


__all__ = [
    "AICoreError",
    "ContextOverflowError",
    "EmbeddingDimensionError",
    "InvalidEmbeddingError",
    "ModelNotFoundError",
    "ProviderConfigurationError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
]
