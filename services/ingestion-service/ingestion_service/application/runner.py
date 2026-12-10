"""Background processing abstraction.

``InlineJobRunner`` runs the pipeline inside the request (deterministic, easy to
test, no runaway CPU on a 2-core laptop). ``BackgroundJobRunner`` runs it as an
asyncio task with a concurrency limit. Select with ``INGESTION_RUN_MODE``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol
from uuid import UUID

from nexus_observability.logging import get_logger

logger = get_logger(__name__)

JobCallable = Callable[[UUID], Awaitable[None]]


class JobRunner(Protocol):
    async def submit(self, job_id: UUID) -> None: ...

    async def shutdown(self) -> None: ...

    @property
    def mode(self) -> str: ...


class InlineJobRunner:
    """Runs the job immediately, in the caller's task."""

    def __init__(self, run: JobCallable) -> None:
        self._run = run

    async def submit(self, job_id: UUID) -> None:
        await self._run(job_id)

    async def shutdown(self) -> None:
        return None

    @property
    def mode(self) -> str:
        return "inline"


class BackgroundJobRunner:
    """Runs jobs as asyncio tasks with bounded concurrency."""

    def __init__(self, run: JobCallable, *, concurrency: int = 1) -> None:
        self._run = run
        self._semaphore = asyncio.Semaphore(max(1, concurrency))
        self._tasks: set[asyncio.Task[None]] = set()

    async def _execute(self, job_id: UUID) -> None:
        async with self._semaphore:
            try:
                await self._run(job_id)
            except Exception:
                logger.exception(
                    "background ingestion task failed", extra={"job_id": str(job_id)}
                )

    async def submit(self, job_id: UUID) -> None:
        task = asyncio.create_task(self._execute(job_id), name=f"ingest-{job_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def shutdown(self) -> None:
        if not self._tasks:
            return
        await asyncio.gather(*list(self._tasks), return_exceptions=True)

    @property
    def mode(self) -> str:
        return "background"


__all__ = ["BackgroundJobRunner", "InlineJobRunner", "JobRunner"]
