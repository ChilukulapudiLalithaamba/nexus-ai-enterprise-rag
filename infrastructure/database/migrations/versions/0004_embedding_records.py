"""Embedding records, vector index state and embedding jobs.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11

On PostgreSQL the migration also ensures the ``vector`` extension exists, creates
``chunk_embeddings.embedding`` as ``vector(384)`` and adds an HNSW cosine index.
HNSW is the default because it handles incremental inserts without a periodic
rebuild. IVFFlat is documented as an alternative for very large, rarely changing
corpora; creating both would double the memory cost for one win.

On SQLite the vector column is a JSON array and no ANN index is created. That is
a development/test fallback, not a production vector store.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIMENSIONS = 384
INDEX_STATUS = ("empty", "building", "ready", "stale", "failed")
JOB_KIND = ("document", "workspace")
JOB_STATE = ("pending", "running", "succeeded", "failed")


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if _is_postgres():
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    embedding_type: sa.types.TypeEngine = sa.JSON()
    if _is_postgres():
        from pgvector.sqlalchemy import Vector

        embedding_type = Vector(EMBEDDING_DIMENSIONS)

    op.create_table(
        "chunk_embeddings",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("chunk_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("embedding_provider", sa.String(60), nullable=False),
        sa.Column("embedding_model", sa.String(160), nullable=False),
        sa.Column("embedding_model_version", sa.String(32), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False),
        sa.Column("embedding", embedding_type, nullable=False),
        sa.Column("content_checksum", sa.String(64), nullable=False),
        sa.Column("chunk_checksum", sa.String(64), nullable=True),
        sa.Column("source_chars", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["document_chunks.id"],
            name="fk_chunk_embeddings_chunk_id_document_chunks",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name="fk_chunk_embeddings_document_id_documents",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id"],
            ["document_versions.id"],
            name="fk_chunk_embeddings_document_version_id_document_versions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_chunk_embeddings_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_chunk_embeddings_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chunk_embeddings"),
        sa.UniqueConstraint(
            "chunk_id",
            "embedding_model",
            "embedding_model_version",
            name="uq_chunk_embeddings_chunk_model",
        ),
    )
    for column in (
        "organization_id",
        "workspace_id",
        "document_id",
        "document_version_id",
        "content_checksum",
    ):
        op.create_index(
            f"ix_chunk_embeddings_{column}", "chunk_embeddings", [column]
        )

    op.create_table(
        "embedding_indexes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("embedding_provider", sa.String(60), nullable=False),
        sa.Column("embedding_model", sa.String(160), nullable=False),
        sa.Column("embedding_model_version", sa.String(32), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False),
        sa.Column("index_type", sa.String(16), nullable=False),
        sa.Column("index_parameters", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*INDEX_STATUS, name="embedding_index_status", native_enum=False, length=16),
            nullable=False,
        ),
        sa.Column("active_embeddings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("stale_embeddings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_built_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_embedding_indexes_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_embedding_indexes_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_embedding_indexes"),
        sa.UniqueConstraint(
            "organization_id", "workspace_id", "name", name="uq_embedding_indexes_scope_name"
        ),
    )
    op.create_index(
        "ix_embedding_indexes_workspace_id", "embedding_indexes", ["workspace_id"]
    )

    op.create_table(
        "embedding_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(*JOB_KIND, name="embedding_job_kind", native_enum=False, length=16),
            nullable=False,
        ),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "state",
            sa.Enum(*JOB_STATE, name="embedding_job_state", native_enum=False, length=16),
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("stats", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_embedding_jobs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_embedding_jobs_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name="fk_embedding_jobs_document_id_documents",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name="fk_embedding_jobs_requested_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_embedding_jobs"),
    )
    for column in ("workspace_id", "document_id", "state"):
        op.create_index(f"ix_embedding_jobs_{column}", "embedding_jobs", [column])

    if _is_postgres():
        op.execute(
            "CREATE INDEX ix_chunk_embeddings_embedding_hnsw ON chunk_embeddings "
            "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
        )


def downgrade() -> None:
    if _is_postgres():
        op.execute("DROP INDEX IF EXISTS ix_chunk_embeddings_embedding_hnsw")
    op.drop_table("embedding_jobs")
    op.drop_index("ix_embedding_indexes_workspace_id", table_name="embedding_indexes")
    op.drop_table("embedding_indexes")
    op.drop_table("chunk_embeddings")
