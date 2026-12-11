"""Error classification for observability and retry decisions."""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any


class ErrorCategory(StrEnum):
    VALIDATION = "validation"
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    TENANT_ISOLATION = "tenant_isolation"
    DATABASE = "database"
    RETRIEVAL = "retrieval"
    EMBEDDING = "embedding"
    LLM_PROVIDER = "llm_provider"
    AGENT_EXECUTION = "agent_execution"
    TOOL_EXECUTION = "tool_execution"
    APPROVAL = "approval"
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    INTERNAL = "internal"


RETRYABLE_CATEGORIES: frozenset[ErrorCategory] = frozenset(
    {
        ErrorCategory.DATABASE,
        ErrorCategory.LLM_PROVIDER,
        ErrorCategory.TIMEOUT,
        ErrorCategory.RATE_LIMIT,
    }
)


def new_error_id() -> str:
    return uuid.uuid4().hex


def is_retryable(category: ErrorCategory) -> bool:
    return category in RETRYABLE_CATEGORIES


def classify_exception(exc: BaseException) -> ErrorCategory:
    """Map an exception to a stable category without exposing details."""
    name = type(exc).__name__.lower()
    message = str(exc).lower()

    if "validation" in name or "valueerror" in name:
        return ErrorCategory.VALIDATION
    if "authentication" in name or "unauthorized" in message:
        return ErrorCategory.AUTHENTICATION
    if "permission" in name or "forbidden" in message or "authorization" in name:
        return ErrorCategory.AUTHORIZATION
    if "tenant" in message:
        return ErrorCategory.TENANT_ISOLATION
    if "timeout" in name or "timeout" in message:
        return ErrorCategory.TIMEOUT
    if "ratelimit" in name or "rate limit" in message or "429" in message:
        return ErrorCategory.RATE_LIMIT
    if "database" in name or "sql" in name or "operationalerror" in name:
        return ErrorCategory.DATABASE
    if "retriev" in name or "retriev" in message:
        return ErrorCategory.RETRIEVAL
    if "embed" in name or "embed" in message:
        return ErrorCategory.EMBEDDING
    if "llm" in name or "provider" in message or "openai" in message or "ollama" in message:
        return ErrorCategory.LLM_PROVIDER
    if "agent" in name:
        return ErrorCategory.AGENT_EXECUTION
    if "tool" in name:
        return ErrorCategory.TOOL_EXECUTION
    if "approval" in name:
        return ErrorCategory.APPROVAL
    return ErrorCategory.INTERNAL


def safe_error_message(exc: BaseException) -> str:
    """Return a generic message that avoids leaking internals."""
    category = classify_exception(exc)
    return f"{category.value} error"


def to_dict(category: ErrorCategory, *, error_id: str | None = None) -> dict[str, Any]:
    return {
        "error_id": error_id or new_error_id(),
        "category": category.value,
        "retryable": is_retryable(category),
    }


__all__ = [
    "RETRYABLE_CATEGORIES",
    "ErrorCategory",
    "classify_exception",
    "is_retryable",
    "new_error_id",
    "safe_error_message",
    "to_dict",
]
