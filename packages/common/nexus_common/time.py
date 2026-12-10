"""Timezone-aware time helpers.

Every timestamp stored by NEXUS AI is UTC. Naive datetimes are treated as UTC
when normalised, never as local time.
"""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Return *value* as an aware UTC datetime.

    Naive input is interpreted as UTC. Aware input is converted.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def to_iso(value: datetime) -> str:
    """Return *value* as an ISO-8601 string with a ``Z`` suffix."""
    return ensure_utc(value).isoformat().replace("+00:00", "Z")
