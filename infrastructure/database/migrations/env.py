"""Alembic environment.

Imports every service model so autogenerate sees the complete schema, and reads
the database URL from the application settings (``DATABASE_URL``), converting
async drivers to their sync equivalents because Alembic runs synchronously.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

ROOT = Path(__file__).resolve().parents[3]
MODULE_ROOTS = (
    "packages/common",
    "packages/contracts",
    "packages/security",
    "packages/observability",
    "packages/ai-core",
    "services/api-gateway",
    "services/identity-service",
    "services/document-service",
    "services/ingestion-service",
    "services/embedding-service",
    "services/retrieval-service",
    "services/ai-orchestrator",
    "services/generation-service",
    "services/evaluation-service",
    "services/audit-service",
    "services/agent-service",
)
for relative in MODULE_ROOTS:
    path = str(ROOT / relative)
    if path not in sys.path:
        sys.path.insert(0, path)

from app.core.models import Base, register_models  # noqa: E402
from app.core.config import Settings  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

register_models()
target_metadata = Base.metadata


def _sync_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        try:
            url = Settings().database_url
        except Exception:  # pragma: no cover - fallback for offline mode
            url = config.get_main_option("sqlalchemy.url")
    url = url.replace("postgresql+asyncpg://", "postgresql+psycopg://")
    url = url.replace("sqlite+aiosqlite://", "sqlite://")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_sync_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _sync_url()
    connectable = engine_from_config(
        configuration, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
