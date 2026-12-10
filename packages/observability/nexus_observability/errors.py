"""Error reporting interface.

The foundation ships a logging reporter. A Sentry (or similar) reporter can be
added by implementing :class:`ErrorReporter`; no vendor SDK is required to run.
"""

from __future__ import annotations

from typing import Any, Protocol

from nexus_observability.correlation import get_request_id
from nexus_observability.logging import get_logger, redact

logger = get_logger(__name__)


class ErrorReporter(Protocol):
    def capture_exception(
        self, exc: BaseException, *, context: dict[str, Any] | None = None
    ) -> str | None: ...

    def capture_message(
        self, message: str, *, level: str = "error", context: dict[str, Any] | None = None
    ) -> str | None: ...


class LoggingErrorReporter:
    """Reports errors through the structured logger."""

    def capture_exception(
        self, exc: BaseException, *, context: dict[str, Any] | None = None
    ) -> str | None:
        logger.error(
            "unhandled_exception",
            exc_info=(type(exc), exc, exc.__traceback__),
            extra={
                "error_type": type(exc).__name__,
                "request_id": get_request_id(),
                "context": redact(context or {}),
            },
        )
        return get_request_id()

    def capture_message(
        self, message: str, *, level: str = "error", context: dict[str, Any] | None = None
    ) -> str | None:
        logger.log(
            getattr(__import__("logging"), level.upper(), 40),
            message,
            extra={"context": redact(context or {})},
        )
        return get_request_id()


class NullErrorReporter:
    def capture_exception(
        self, exc: BaseException, *, context: dict[str, Any] | None = None
    ) -> str | None:
        return None

    def capture_message(
        self, message: str, *, level: str = "error", context: dict[str, Any] | None = None
    ) -> str | None:
        return None


__all__ = ["ErrorReporter", "LoggingErrorReporter", "NullErrorReporter"]
