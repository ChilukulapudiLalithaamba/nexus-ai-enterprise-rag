"""Document intelligence columns added in Phase 3.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-11

Phase 3 extended the document, version and chunk tables. The development
``create_all`` path always had these columns; the migration chain did not, so a
database built with ``alembic upgrade head`` could not run ingestion. This
revision closes that gap without touching existing data.

Every new column is nullable or has a server default, so the migration is safe on
a populated database.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # -------------------------------------------------------------- documents
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("duplicate_of_document_id", sa.Uuid(as_uuid=True), nullable=True))
        batch.add_column(sa.Column("processing_config", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("last_processed_version", sa.Integer(), nullable=True))
        batch.add_column(
            sa.Column("restored_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch.create_foreign_key(
            "fk_documents_duplicate_of_document_id_documents",
            "documents",
            ["duplicate_of_document_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.execute("UPDATE documents SET processing_config = '{}' WHERE processing_config IS NULL")
    with op.batch_alter_table("documents") as batch:
        batch.alter_column("processing_config", existing_type=sa.JSON(), nullable=False)

    # ------------------------------------------------------- document_versions
    with op.batch_alter_table("document_versions") as batch:
        batch.add_column(sa.Column("parent_version_id", sa.Uuid(as_uuid=True), nullable=True))
        batch.add_column(
            sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch.add_column(sa.Column("parser_version", sa.String(64), nullable=True))
        batch.add_column(sa.Column("processing_duration_ms", sa.Float(), nullable=True))
        batch.add_column(sa.Column("extracted_metadata", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("change_summary", sa.JSON(), nullable=True))
        batch.add_column(
            sa.Column("restored_from_version_id", sa.Uuid(as_uuid=True), nullable=True)
        )
        batch.create_foreign_key(
            "fk_document_versions_parent_version_id_document_versions",
            "document_versions",
            ["parent_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_document_versions_restored_from_version_id_document_versions",
            "document_versions",
            ["restored_from_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.execute("UPDATE document_versions SET extracted_metadata = '{}' WHERE extracted_metadata IS NULL")
    op.execute("UPDATE document_versions SET change_summary = '{}' WHERE change_summary IS NULL")
    with op.batch_alter_table("document_versions") as batch:
        batch.alter_column("extracted_metadata", existing_type=sa.JSON(), nullable=False)
        batch.alter_column("change_summary", existing_type=sa.JSON(), nullable=False)

    # --------------------------------------------------------- document_chunks
    with op.batch_alter_table("document_chunks") as batch:
        batch.add_column(
            sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(sa.Column("chunk_id", sa.String(128), nullable=True))
        batch.add_column(sa.Column("parent_chunk_id", sa.Uuid(as_uuid=True), nullable=True))
        batch.add_column(sa.Column("block_type", sa.String(64), nullable=True))
        batch.add_column(sa.Column("section_heading", sa.String(255), nullable=True))
        batch.add_column(sa.Column("source_location", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("checksum", sa.String(64), nullable=True))
        batch.add_column(
            sa.Column("is_parent", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.add_column(sa.Column("language", sa.String(16), nullable=True))
        batch.add_column(sa.Column("version_number", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_document_chunks_parent_chunk_id_document_chunks",
            "document_chunks",
            ["parent_chunk_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.execute("UPDATE document_chunks SET source_location = '{}' WHERE source_location IS NULL")
    with op.batch_alter_table("document_chunks") as batch:
        batch.alter_column("source_location", existing_type=sa.JSON(), nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("document_chunks") as batch:
        batch.drop_constraint(
            "fk_document_chunks_parent_chunk_id_document_chunks", type_="foreignkey"
        )
        for column in (
            "chunk_index",
            "chunk_id",
            "parent_chunk_id",
            "block_type",
            "section_heading",
            "source_location",
            "checksum",
            "is_parent",
            "language",
            "version_number",
        ):
            batch.drop_column(column)

    with op.batch_alter_table("document_versions") as batch:
        batch.drop_constraint(
            "fk_document_versions_parent_version_id_document_versions", type_="foreignkey"
        )
        batch.drop_constraint(
            "fk_document_versions_restored_from_version_id_document_versions",
            type_="foreignkey",
        )
        for column in (
            "parent_version_id",
            "is_current",
            "parser_version",
            "processing_duration_ms",
            "extracted_metadata",
            "change_summary",
            "restored_from_version_id",
        ):
            batch.drop_column(column)

    with op.batch_alter_table("documents") as batch:
        batch.drop_constraint(
            "fk_documents_duplicate_of_document_id_documents", type_="foreignkey"
        )
        for column in (
            "duplicate_of_document_id",
            "processing_config",
            "last_processed_version",
            "restored_at",
        ):
            batch.drop_column(column)
