"""Async engine, session factory, transaction helper and DB health check."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

#: The transaction opened by :meth:`Database.transaction` for the current task.
#: Collaborators (e.g. the audit writer) reuse it instead of opening a second
#: connection, which would deadlock on SQLite and waste connections elsewhere.
_current_session: ContextVar[AsyncSession | None] = ContextVar(
    "nexus_current_session", default=None
)


def get_current_session() -> AsyncSession | None:
    """Return the session bound to the active transaction, if any."""
    return _current_session.get()


@dataclass(frozen=True)
class DatabaseHealth:
    """Result of a database connectivity probe."""

    healthy: bool
    latency_ms: float
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"healthy": self.healthy, "latency_ms": self.latency_ms}
        if self.error:
            payload["error"] = self.error
        return payload


class Database:
    """Owns the engine for one process (one instance per application)."""

    def __init__(
        self,
        url: str,
        *,
        echo: bool = False,
        pool_size: int = 5,
        max_overflow: int = 10,
        pool_timeout: float = 30.0,
        pool_recycle: int = 1800,
        statement_timeout_ms: int = 15_000,
    ) -> None:
        self.url = url
        self._is_sqlite = url.startswith("sqlite")
        options: dict[str, Any] = {"echo": echo, "future": True}

        if self._is_sqlite:
            options["connect_args"] = {"check_same_thread": False, "timeout": 30}
            if ":memory:" in url:
                # One shared connection: use a temporary file database instead
                # when several sessions must run concurrently.
                options["poolclass"] = StaticPool
        else:
            options.update(
                pool_size=pool_size,
                max_overflow=max_overflow,
                pool_timeout=pool_timeout,
                pool_recycle=pool_recycle,
                pool_pre_ping=True,
                connect_args={
                    "server_settings": {"application_name": "nexus-ai"},
                    "command_timeout": statement_timeout_ms / 1000,
                },
            )

        self.engine: AsyncEngine = create_async_engine(url, **options)
        if self._is_sqlite:
            self._configure_sqlite()
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
            autoflush=False,
        )

    def _configure_sqlite(self) -> None:
        """Enable foreign keys and WAL so concurrent readers do not block writers."""
        from sqlalchemy import event

        @event.listens_for(self.engine.sync_engine, "connect")
        def _set_pragmas(dbapi_connection, connection_record) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
            finally:
                cursor.close()

    @property
    def dialect(self) -> str:
        return self.engine.dialect.name

    def session(self) -> AsyncSession:
        """Return a new session. Callers own the transaction."""
        return self.session_factory()

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """Session scope that commits on success and rolls back on error."""
        session = self.session_factory()
        token = _current_session.set(session)
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            _current_session.reset(token)
            await session.close()

    @asynccontextmanager
    async def read_only(self) -> AsyncIterator[AsyncSession]:
        """Session scope for reads.

        The transaction is committed (not rolled back) on success: with
        ``expire_on_commit=False`` this keeps loaded rows usable by the mapping
        code that runs after the block, and it releases the connection either
        way.
        """
        session = self.session_factory()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def health_check(self, timeout_seconds: float = 2.0) -> DatabaseHealth:
        """Run ``SELECT 1``. Never raises: failures are reported in the result."""
        started = time.perf_counter()
        try:
            async with self.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            latency = (time.perf_counter() - started) * 1000
            return DatabaseHealth(healthy=True, latency_ms=round(latency, 2))
        except (SQLAlchemyError, OSError) as exc:
            latency = (time.perf_counter() - started) * 1000
            return DatabaseHealth(
                healthy=False,
                latency_ms=round(latency, 2),
                error=f"{type(exc).__name__}: {str(exc)[:200]}",
            )

    async def create_all(self) -> None:
        """Create tables directly (development and tests only — use Alembic otherwise)."""
        from nexus_common.db.base import Base

        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def dispose(self) -> None:
        await self.engine.dispose()


__all__ = ["Database", "DatabaseHealth", "get_current_session"]
