"""Identifier helpers."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4


def new_uuid() -> UUID:
    """Return a new random (version 4) UUID."""
    return uuid4()


def new_uuid_str() -> str:
    """Return a new random UUID as a string."""
    return str(uuid4())


def is_uuid(value: Any) -> bool:
    """Return ``True`` when *value* is a valid UUID (string or ``UUID``)."""
    if isinstance(value, UUID):
        return True
    if not isinstance(value, str):
        return False
    try:
        UUID(value)
    except (ValueError, AttributeError, TypeError):
        return False
    return True
