"""Structured filter translation for both retrieval backends.

Filters are compiled into the SQL query, never applied after ranking. Tenant
columns are added by the retrievers and are not part of this module, so a caller
cannot widen its scope through a filter.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion
from nexus_contracts.retrieval import RetrievalFilters


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 string into an aware UTC datetime."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def applied_filters(filters: RetrievalFilters) -> dict[str, Any]:
    """Return the filters actually in force, for the response and the audit log."""
    return filters.model_dump(mode="json", exclude_none=True, exclude_defaults=False)


def sqlalchemy_version_conditions(
    filters: RetrievalFilters, *, version: type[DocumentVersion] = DocumentVersion
) -> list[Any]:
    if filters.version_policy == "current":
        return [version.is_current.is_(True)]
    if filters.version_policy == "specific":
        return [version.version == filters.document_version]
    return []


def sqlalchemy_conditions(
    filters: RetrievalFilters,
    *,
    chunk: type[DocumentChunk] = DocumentChunk,
    document: type[Document] = Document,
    version: type[DocumentVersion] = DocumentVersion,
) -> list[Any]:
    """Build portable SQLAlchemy conditions (SQLite and PostgreSQL)."""
    conditions: list[Any] = list(sqlalchemy_version_conditions(filters, version=version))

    if filters.document_ids:
        conditions.append(chunk.document_id.in_(list(filters.document_ids)))
    if filters.mime_types:
        conditions.append(document.mime_type.in_(list(filters.mime_types)))
    if filters.uploaded_after:
        conditions.append(document.created_at >= parse_timestamp(filters.uploaded_after))
    if filters.uploaded_before:
        conditions.append(document.created_at <= parse_timestamp(filters.uploaded_before))
    if filters.modified_after:
        conditions.append(document.updated_at >= parse_timestamp(filters.modified_after))
    if filters.modified_before:
        conditions.append(document.updated_at <= parse_timestamp(filters.modified_before))
    if filters.page_numbers:
        conditions.append(chunk.page_number.in_(list(filters.page_numbers)))
    if filters.sections:
        heading = sa.func.lower(
            sa.func.coalesce(chunk.section_heading, chunk.section, "")
        )
        conditions.append(heading.in_([section.lower() for section in filters.sections]))
    if filters.author:
        author = document.doc_metadata["original"]["author"].as_string()
        conditions.append(sa.func.lower(author) == filters.author.lower())
    for key, value in (filters.custom or {}).items():
        expression = document.doc_metadata["custom"][key].as_string()
        conditions.append(expression == value)
    return conditions


def postgres_conditions(filters: RetrievalFilters) -> tuple[list[str], dict[str, Any]]:
    """Build SQL fragments and bound parameters for the PostgreSQL retrievers.

    Aliases: ``c`` = document_chunks, ``d`` = documents, ``v`` = document_versions.
    Only constant fragments are substituted; every value is a bound parameter.
    """
    fragments: list[str] = []
    params: dict[str, Any] = {}

    if filters.version_policy == "current":
        fragments.append("v.is_current = TRUE")
    elif filters.version_policy == "specific":
        fragments.append("v.version = :filter_version")
        params["filter_version"] = filters.document_version

    if filters.document_ids:
        fragments.append("c.document_id IN :filter_document_ids")
        params["filter_document_ids"] = [str(value) for value in filters.document_ids]
    if filters.mime_types:
        fragments.append("d.mime_type IN :filter_mime_types")
        params["filter_mime_types"] = list(filters.mime_types)
    if filters.uploaded_after:
        fragments.append("d.created_at >= CAST(:filter_uploaded_after AS timestamptz)")
        params["filter_uploaded_after"] = filters.uploaded_after
    if filters.uploaded_before:
        fragments.append("d.created_at <= CAST(:filter_uploaded_before AS timestamptz)")
        params["filter_uploaded_before"] = filters.uploaded_before
    if filters.modified_after:
        fragments.append("d.updated_at >= CAST(:filter_modified_after AS timestamptz)")
        params["filter_modified_after"] = filters.modified_after
    if filters.modified_before:
        fragments.append("d.updated_at <= CAST(:filter_modified_before AS timestamptz)")
        params["filter_modified_before"] = filters.modified_before
    if filters.page_numbers:
        fragments.append("c.page_number IN :filter_page_numbers")
        params["filter_page_numbers"] = list(filters.page_numbers)
    if filters.sections:
        fragments.append(
            "LOWER(COALESCE(c.section_heading, c.section, '')) IN :filter_sections"
        )
        params["filter_sections"] = [section.lower() for section in filters.sections]
    if filters.author:
        fragments.append("LOWER(d.doc_metadata -> 'original' ->> 'author') = :filter_author")
        params["filter_author"] = filters.author.lower()
    for index, (key, value) in enumerate((filters.custom or {}).items()):
        fragments.append(
            f"d.doc_metadata -> 'custom' ->> :filter_custom_key_{index} = :filter_custom_value_{index}"
        )
        params[f"filter_custom_key_{index}"] = key
        params[f"filter_custom_value_{index}"] = value
    return fragments, params


__all__ = [
    "applied_filters",
    "parse_timestamp",
    "postgres_conditions",
    "sqlalchemy_conditions",
    "sqlalchemy_version_conditions",
]
