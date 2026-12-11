"""Structured JSON logging with redaction.

Every record carries ``service``, ``request_id`` and ``correlation_id`` when a
request context is bound. Sensitive keys never reach the sink in cleartext.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from nexus_common.constants import SENSITIVE_LOG_KEYS

from nexus_observability.correlation import get_correlation_id, get_request_id, get_trace_id

REDACTED = "***REDACTED***"

_RESERVED_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


def redact(value: Any, *, depth: int = 0) -> Any:
    """Recursively mask sensitive mapping keys and bearer tokens."""
    if depth > 6:
        return "<max-depth>"
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if key_str.lower() in SENSITIVE_LOG_KEYS:
                cleaned[key_str] = REDACTED
            else:
                cleaned[key_str] = redact(item, depth=depth + 1)
        return cleaned
    if isinstance(value, (list, tuple, set)):
        return [redact(item, depth=depth + 1) for item in value]
    if isinstance(value, str) and value.lower().startswith("bearer "):
        return f"Bearer {REDACTED}"
    return value


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON objects."""

    def __init__(self, *, service_name: str, environment: str = "development") -> None:
        super().__init__()
        self.service_name = service_name
        self.environment = environment

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat().replace(
                "+00:00", "Z"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.service_name,
            "environment": self.environment,
        }

        request_id = get_request_id()
        if request_id:
            payload["request_id"] = request_id
        correlation_id = get_correlation_id()
        if correlation_id:
            payload["correlation_id"] = correlation_id
        trace_id = get_trace_id()
        if trace_id:
            payload["trace_id"] = trace_id

        for key, value in record.__dict__.items():
            if key in _RESERVED_ATTRS or key.startswith("_"):
                continue
            if key in ("request_id", "correlation_id", "service", "environment"):
                continue
            payload[key] = redact(value)

        if record.exc_info:
            payload["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": redact(str(record.exc_info[1])),
            }
            payload["stacktrace"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str, ensure_ascii=False)


class HumanFormatter(logging.Formatter):
    """Compact readable format for local development."""

    def format(self, record: logging.LogRecord) -> str:
        request_id = get_request_id()
        prefix = f"[{request_id[:8]}] " if request_id else ""
        base = f"{self.formatTime(record, '%H:%M:%S')} {record.levelname:<8} {record.name}: {prefix}{record.getMessage()}"
        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)
        return base


def configure_logging(
    *,
    level: str = "INFO",
    service_name: str = "nexus-ai",
    environment: str = "development",
    json_logs: bool = True,
) -> None:
    """Configure the root logger once (idempotent)."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    handler = logging.StreamHandler(stream=sys.stdout)
    if json_logs:
        handler.setFormatter(JsonFormatter(service_name=service_name, environment=environment))
    else:
        handler.setFormatter(HumanFormatter())

    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)

    # Keep third-party noise down but never silence errors.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("python_multipart").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


__all__ = [
    "REDACTED",
    "HumanFormatter",
    "JsonFormatter",
    "configure_logging",
    "get_logger",
    "redact",
]
