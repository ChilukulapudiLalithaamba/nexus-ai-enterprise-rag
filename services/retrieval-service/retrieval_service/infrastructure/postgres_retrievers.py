"""PostgreSQL retrievers: pgvector dense search and full-text sparse search.

Both queries are tenant-scoped, exclude soft-deleted documents, and apply
metadata filters in SQL so row-level filtering never happens after ranking.
"""

from __future__ import annotations

import string
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_common.db.session import Database
from nexus_contracts.retrieval import RetrievalFilters

from retrieval_service.application.interfaces import SearchHit, SearchQuery

_BASE_COLUMNS = """
    c.id AS chunk_id,
    c.document_id AS document_id,
    d.title AS document_title,
    c.content AS content,
    c.ordinal AS ordinal,
    c.page_number AS page_number,
    c.chunk_metadata AS chunk_metadata,
    d.mime_type AS mime_type
"""


# SQL text is assembled with string.Template: only the constant column list and
# the constant WHERE fragments are substituted. Every user value is a bound
# parameter, so no request data reaches the SQL string itself.
_DENSE_SQL = string.Template(
    """
    SELECT $columns,
           1 - (c.embedding <=> CAST(:vector AS vector)) AS score
    FROM document_chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE $where
    ORDER BY c.embedding <=> CAST(:vector AS vector)
    LIMIT :limit
    """
)

_SPARSE_SQL = string.Template(
    """
    SELECT $columns,
           ts_rank_cd(
               to_tsvector('english', c.content),
               plainto_tsquery('english', :query_text)
           ) AS score
    FROM document_chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE $where
    ORDER BY score DESC, c.ordinal ASC
    LIMIT :limit
    """
)


def _filter_fragments(filters: RetrievalFilters) -> tuple[list[str], dict[str, Any]]:
    fragments: list[str] = []
    params: dict[str, Any] = {}
    if filters.document_ids:
        fragments.append("c.document_id IN :document_ids")
        params["document_ids"] = [UUID(str(value)) for value in filters.document_ids]
    if filters.mime_types:
        fragments.append("d.mime_type IN :mime_types")
        params["mime_types"] = list(filters.mime_types)
    if filters.uploaded_after:
        fragments.append("d.created_at >= CAST(:uploaded_after AS timestamptz)")
        params["uploaded_after"] = filters.uploaded_after
    return fragments, params


def _to_hit(row: Any, *, score: float) -> SearchHit:
    return SearchHit(
        chunk_id=row.chunk_id,
        document_id=row.document_id,
        document_title=row.document_title,
        content=row.content,
        ordinal=row.ordinal,
        page_number=row.page_number,
        score=score,
        metadata={
            **(row.chunk_metadata or {}),
            "mime_type": row.mime_type,
            "backend": "postgresql",
        },
    )


def vector_literal(vector: list[float]) -> str:
    """Render a pgvector text literal (avoids a DBAPI type adapter)."""
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


class PostgresDenseRetriever:
    """ANN search over ``document_chunks.embedding`` (cosine distance)."""

    name = "pgvector_dense"

    def __init__(self, database: Database, embeddings: EmbeddingProvider) -> None:
        self._database = database
        self._embeddings = embeddings

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        vector = await self._embeddings.embed_query(query.text)
        filters, params = _filter_fragments(query.filters)
        where = [
            "c.organization_id = :organization_id",
            "c.workspace_id = :workspace_id",
            "d.deleted_at IS NULL",
            "c.embedding IS NOT NULL",
            *filters,
        ]
        statement = sa.text(
            _DENSE_SQL.substitute(columns=_BASE_COLUMNS, where=" AND ".join(where))
        ).bindparams(
            sa.bindparam("document_ids", expanding=True),
            sa.bindparam("mime_types", expanding=True),
        )
        params.update(
            {
                "organization_id": query.organization_id,
                "workspace_id": query.workspace_id,
                "vector": vector_literal(vector),
                "limit": limit,
            }
        )
        async with self._database.read_only() as session:
            rows = (await session.execute(statement, params)).all()
        return [_to_hit(row, score=float(row.score or 0.0)) for row in rows]


class PostgresSparseRetriever:
    """Full-text search with ``ts_rank_cd`` over an english tsvector."""

    name = "postgres_fts"

    def __init__(self, database: Database) -> None:
        self._database = database

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        filters, params = _filter_fragments(query.filters)
        where = [
            "c.organization_id = :organization_id",
            "c.workspace_id = :workspace_id",
            "d.deleted_at IS NULL",
            "to_tsvector('english', c.content) @@ plainto_tsquery('english', :query_text)",
            *filters,
        ]
        statement = sa.text(
            _SPARSE_SQL.substitute(columns=_BASE_COLUMNS, where=" AND ".join(where))
        ).bindparams(
            sa.bindparam("document_ids", expanding=True),
            sa.bindparam("mime_types", expanding=True),
        )
        params.update(
            {
                "organization_id": query.organization_id,
                "workspace_id": query.workspace_id,
                "query_text": query.text,
                "limit": limit,
            }
        )
        async with self._database.read_only() as session:
            rows = (await session.execute(statement, params)).all()
        return [_to_hit(row, score=float(row.score or 0.0)) for row in rows]


class PostgresIndexInspector:
    """Readiness helper: is the pgvector extension installed?"""

    def __init__(self, database: Database) -> None:
        self._database = database

    async def pgvector_enabled(self) -> bool:
        statement = sa.text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        async with self._database.read_only() as session:
            return (await session.execute(statement)).first() is not None


__all__ = [
    "PostgresDenseRetriever",
    "PostgresIndexInspector",
    "PostgresSparseRetriever",
    "vector_literal",
]
