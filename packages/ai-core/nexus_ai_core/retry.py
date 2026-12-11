"""Small async retry helper with exponential backoff.

Used by remote providers. It retries only transient failures (connection errors,
timeouts, 5xx responses); configuration and 4xx errors fail immediately.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    backoff_seconds: float = 0.5
    max_backoff_seconds: float = 8.0
    jitter: float = 0.0

    def __post_init__(self) -> None:
        if self.attempts < 1:
            raise ValueError("attempts must be at least 1")
        if self.backoff_seconds < 0 or self.max_backoff_seconds < 0:
            raise ValueError("backoff values must not be negative")

    def delay(self, attempt: int) -> float:
        """Delay before retry number *attempt* (1-based)."""
        base = min(self.max_backoff_seconds, self.backoff_seconds * (2 ** (attempt - 1)))
        if self.jitter:
            base += random.uniform(0, self.jitter)  # noqa: S311 - timing jitter only
        return base


async def retry_async[T](
    operation: Callable[[], Awaitable[T]],
    *,
    policy: RetryPolicy,
    retry_if: Callable[[Exception], bool],
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Run *operation*, retrying transient failures."""
    last_error: Exception | None = None
    for attempt in range(1, policy.attempts + 1):
        try:
            return await operation()
        except Exception as exc:
            last_error = exc
            if attempt >= policy.attempts or not retry_if(exc):
                raise
            await sleep(policy.delay(attempt))
    assert last_error is not None
    raise last_error


__all__ = ["RetryPolicy", "retry_async"]
