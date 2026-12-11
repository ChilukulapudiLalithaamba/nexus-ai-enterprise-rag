"""Request and correlation identifiers bound to the current task context."""

from __future__ import annotations

from contextvars import ContextVar, Token
from uuid import uuid4

_request_id: ContextVar[str | None] = ContextVar("nexus_request_id", default=None)
_correlation_id: ContextVar[str | None] = ContextVar("nexus_correlation_id", default=None)
_trace_id: ContextVar[str | None] = ContextVar("nexus_trace_id", default=None)


def new_request_id() -> str:
    return uuid4().hex


def set_request_id(value: str) -> Token[str | None]:
    return _request_id.set(value)


def reset_request_id(token: Token[str | None]) -> None:
    _request_id.reset(token)


def get_request_id() -> str | None:
    return _request_id.get()


def set_correlation_id(value: str | None) -> Token[str | None]:
    return _correlation_id.set(value)


def reset_correlation_id(token: Token[str | None]) -> None:
    _correlation_id.reset(token)


def get_correlation_id() -> str | None:
    return _correlation_id.get()


def set_trace_id(value: str | None) -> Token[str | None]:
    return _trace_id.set(value)


def reset_trace_id(token: Token[str | None]) -> None:
    _trace_id.reset(token)


def get_trace_id() -> str | None:
    return _trace_id.get()


def new_trace_id() -> str:
    return uuid4().hex


def sanitize_id(value: str | None, *, max_length: int = 128) -> str | None:
    """Accept only a safe character set for an inbound identifier."""
    if not value:
        return None
    candidate = value.strip()[:max_length]
    if not candidate or not all(char.isalnum() or char in "-_.:" for char in candidate):
        return None
    return candidate


__all__ = [
    "get_correlation_id",
    "get_request_id",
    "get_trace_id",
    "new_request_id",
    "new_trace_id",
    "reset_correlation_id",
    "reset_request_id",
    "reset_trace_id",
    "sanitize_id",
    "set_correlation_id",
    "set_request_id",
    "set_trace_id",
]
