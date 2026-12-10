"""NEXUS AI shared kernel.

Small, dependency-light building blocks used by every service: identifiers,
time handling, the exception hierarchy, response envelopes, pagination and the
database primitives (declarative base, mixins, session factory, health check).

This package must not import from any service or from the other ``nexus_*``
packages, to keep the dependency graph acyclic.
"""

from nexus_common.constants import (
    API_V1_PREFIX,
    CORRELATION_ID_HEADER,
    REQUEST_ID_HEADER,
)
from nexus_common.exceptions import (
    AppError,
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
    PermissionDeniedError,
    RateLimitedError,
    ServiceUnavailableError,
    UnsupportedMediaTypeError,
    ValidationError,
)
from nexus_common.ids import is_uuid, new_uuid, new_uuid_str
from nexus_common.pagination import Page, PageParams
from nexus_common.responses import ApiError, ApiResponse, ErrorBody, ResponseMeta
from nexus_common.time import ensure_utc, utcnow

__all__ = [
    "API_V1_PREFIX",
    "CORRELATION_ID_HEADER",
    "REQUEST_ID_HEADER",
    "ApiError",
    "ApiResponse",
    "AppError",
    "AuthenticationError",
    "ConfigurationError",
    "ConflictError",
    "ErrorBody",
    "NotFoundError",
    "Page",
    "PageParams",
    "PayloadTooLargeError",
    "PermissionDeniedError",
    "RateLimitedError",
    "ResponseMeta",
    "ServiceUnavailableError",
    "UnsupportedMediaTypeError",
    "ValidationError",
    "ensure_utc",
    "is_uuid",
    "new_uuid",
    "new_uuid_str",
    "utcnow",
]
