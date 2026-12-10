"""Constants shared across NEXUS AI services."""

from __future__ import annotations

from typing import Final

APP_NAME: Final[str] = "NEXUS AI"
APP_SLUG: Final[str] = "nexus-ai"
APP_VERSION: Final[str] = "0.1.0"
API_V1_PREFIX: Final[str] = "/api/v1"

REQUEST_ID_HEADER: Final[str] = "X-Request-ID"
CORRELATION_ID_HEADER: Final[str] = "X-Correlation-ID"
TRACEPARENT_HEADER: Final[str] = "traceparent"

#: Default embedding dimension of the built-in hashing embedder.
#: ``vector(384)`` is created by the initial migration.
DEFAULT_EMBEDDING_DIMENSIONS: Final[int] = 384

#: Hard ceiling for a single request body (bytes). Individual routes may be
#: stricter (uploads), but the middleware never lets more than this through.
MAX_REQUEST_BYTES: Final[int] = 64 * 1024 * 1024

#: Keys that must never reach a log sink in cleartext.
SENSITIVE_LOG_KEYS: Final[frozenset[str]] = frozenset(
    {
        "password",
        "new_password",
        "current_password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "api_key",
        "secret",
        "client_secret",
        "cookie",
        "set-cookie",
        "embedding",
    }
)
