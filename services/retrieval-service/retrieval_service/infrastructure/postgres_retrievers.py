"""PostgreSQL retrievers: pgvector dense search and full-text lexical search.

Both queries are tenant-scoped, exclude soft-deleted and archived documents and
apply metadata filters in SQL, so row-level filtering never happens after
ranking.

Dense search uses the pgvector cosine operator (``<=>``). Lexical search uses
PostgreSQL full-text search with ``websearch_to_tsquery`` (which understands
quoted phrases) to select a candidate window, then scores that window with real
BM25 in Python. ``ts_rank_cd`` alone is not BM25, and it is not reported as such.
"""

from __future__ import annotations

import json
import string
from typing import Any

import sqlalchemy as sa
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_common.db.session import Database
from nexus_contracts.retrieval import RetrievalFilters

from retrieval_service.application.bm25 import (
    Bm25Scorer,
    is_identifier,
    matched_phrases,
    matched_terms,
    query_terms,
    tokenize,
)
from retrieval_service.application.filters import postgres_conditions
from retrieval_service.application.interfaces import SearchHit, SearchQuery

_BASE_COLUMNS = """
    c.id AS chunk_id,
    c.document_id AS document_id,
    d.title AS document_title,
    c.content AS content,
    c.ordinal AS ordinal,
    c.page_number AS page_number,
    c.chunk_metadata AS chunk_metadata,
    d.mime_type AS mime_type,
    v.version AS document_version,
    c.parent_chunk_id AS parent_chunk_id,
    c.section_heading AS section_heading,
    c.is_parent AS is_parent,
    d.created_at AS uploaded_at,
    v.created_at AS version_created_at,
    (d.doc_metadata -> 'original' ->> 'modified_at') AS file_modified_at
"""

_FROM = """
    FROM document_chunks c
    JOIN documents d ON d.id = c.document_id
    JOIN document_versions v ON v.id = c.document_version_id
"""

# SQL text is assembled with string.Template: only constant column lists and
# constant WHERE fragments are substituted. Every user value is a bound
# parameter, so no request data reaches the SQL string itself.
_DENSE_SQL = string.Template(
    """
    SELECT $columns,
           1 - (c.embedding <=> CAST(:vector AS vector)) AS score
    $from
    WHERE $where
    ORDER BY c.embedding <=> CAST(:vector AS vector)
    LIMIT :limit
    """
)

_LEXICAL_SQL = string.Template(
    """
    SELECT $columns,
           ts_rank_cd(
               to_tsvector('english', c.content),
               websearch_to_tsquery('english', :query_text)
           ) AS lexical_rank
    $from
    WHERE $where
    ORDER BY lexical_rank DESC
    LIMIT :candidate_limit
    """
)


def _metadata(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _to_hit(
    row: Any,
    *,
    score: float,
    method: str,
    dense_score: float | None = None,
    sparse_score: float | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> SearchHit:
    return SearchHit(
        chunk_id=row.chunk_id,
        document_id=row.document_id,
        document_title=row.document_title,
        content=row.content,
        ordinal=row.ordinal,
        page_number=row.page_number,
        score=score,
        dense_score=dense_score,
        sparse_score=sparse_score,
        metadata={
            **_metadata(row.chunk_metadata),
            "mime_type": row.mime_type,
            "backend": "postgresql",
            **(extra_metadata or {}),
        },
        document_version=row.document_version,
        parent_chunk_id=row.parent_chunk_id,
        section_heading=row.section_heading,
        is_parent=bool(row.is_parent),
        retrieval_method=method,
        uploaded_at=row.uploaded_at,
        version_created_at=row.version_created_at,
        file_modified_at=row.file_modified_at,
    )


def _base_where(query: SearchQuery) -> tuple[list[str], dict[str, Any]]:
    fragments, params = postgres_conditions(query.filters)
    where = [
        "c.organization_id = :organization_id",
        "c.workspace_id = :workspace_id",
        "d.deleted_at IS NULL",
        "d.status != 'archived'",
        *fragments,
    ]
    params.update(
        {"organization_id": query.organization_id, "workspace_id": query.workspace_id}
    )
    return where, params


def _expanding_binds(filters: RetrievalFilters) -> list[Any]:
    binds: list[Any] = [
        sa.bindparam("filter_document_ids", expanding=True),
        sa.bindparam("filter_mime_types", expanding=True),
        sa.bindparam("filter_page_numbers", expanding=True),
        sa.bindparam("filter_sections", expanding=True),
    ]
    # Only bind the names that the statement actually contains.
    names = {
        "filter_document_ids": bool(filters.document_ids),
        "filter_mime_types": bool(filters.mime_types),
        "filter_page_numbers": bool(filters.page_numbers),
        "filter_sections": bool(filters.sections),
    }
    return [bind for bind in binds if names[str(bind.key)]]


def vector_literal(vector: list[float]) -> str:
    """Render a pgvector text literal (avoids a DBAPI type adapter)."""
    return "[" + ",".join(f"{value:.6f}" for value in vector) + "]"


class PostgresDenseRetriever:
    """ANN search over ``document_chunks.embedding`` (cosine distance)."""

    name = "pgvector_dense"

    def __init__(
        self,
        database: Database,
        embeddings: EmbeddingProvider,
        *,
        ef_search: int = 40,
    ) -> None:
        self._database = database
        self._embeddings = embeddings
        # pgvector query-time recall/speed knob; validated integer only.
        self._ef_search = max(1, min(int(ef_search), 1000))

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        vector = await self._embeddings.embed_query(query.text)
        where, params = _base_where(query)
        where.append("c.embedding IS NOT NULL")
        # Only vectors stored for the configured model and version may be
        # ranked. Changing the model cannot silently mix incompatible vectors.
        where.append(
            "EXISTS (SELECT 1 FROM chunk_embeddings ce "
            "WHERE ce.chunk_id = c.id "
            "AND ce.embedding_model = :embedding_model "
            "AND ce.embedding_model_version = :embedding_model_version "
            "AND ce.embedding_dimension = :embedding_dimension)"
        )
        params.update(
            {
                "embedding_model": self._embeddings.model,
                "embedding_model_version": self._embeddings.version,
                "embedding_dimension": self._embeddings.dimensions,
            }
        )
        if query.min_dense_score is not None:
            where.append("c.embedding <=> CAST(:vector AS vector) <= :max_distance")
            params["max_distance"] = max(0.0, 1.0 - query.min_dense_score)
        statement = sa.text(
            _DENSE_SQL.substitute(
                columns=_BASE_COLUMNS, where=" AND ".join(where), **{"from": _FROM}
            )
        ).bindparams(*_expanding_binds(query.filters))
        params.update(
            {
                "vector": vector_literal(vector),
                "limit": limit,
            }
        )
        async with self._database.read_only() as session:
            await session.execute(
                sa.text(f"SET LOCAL hnsw.ef_search = {self._ef_search}")
            )
            rows = (await session.execute(statement, params)).all()
        return [
            _to_hit(
                row,
                score=float(row.score or 0.0),
                method="dense",
                dense_score=float(row.score or 0.0),
            )
            for row in rows
        ]


class PostgresLexicalRetriever:
    """Full-text candidate selection, then BM25 scoring of that window."""

    name = "postgres_fts_bm25"

    def __init__(
        self,
        database: Database,
        *,
        k1: float = 1.2,
        b: float = 0.75,
        phrase_weight: float = 0.2,
        candidate_limit: int = 2000,
    ) -> None:
        self._database = database
        self._scorer = Bm25Scorer(k1=k1, b=b)
        self._phrase_weight = max(0.0, phrase_weight)
        self._candidate_limit = max(1, candidate_limit)

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        terms = query.terms or tuple(query_terms(query.text))
        if not terms:
            return []

        where, params = _base_where(query)
        where.append(
            "to_tsvector('english', c.content) @@ websearch_to_tsquery('english', :query_text)"
        )
        statement = sa.text(
            _LEXICAL_SQL.substitute(
                columns=_BASE_COLUMNS, **{"from": _FROM}, where=" AND ".join(where)
            )
        ).bindparams(*_expanding_binds(query.filters))
        candidate_limit = min(
            self._candidate_limit, query.candidate_limit or self._candidate_limit
        )
        params.update(
            {
                "query_text": query.text,
                "candidate_limit": candidate_limit,
            }
        )
        async with self._database.read_only() as session:
            rows = (await session.execute(statement, params)).all()
        if not rows:
            return []

        tokenized = [tokenize(row.content) for row in rows]
        scores = self._scorer.score_corpus(list(terms), tokenized)
        scored: list[tuple[float, Any, list[str], list[str]]] = []
        for row, document_tokens, score in zip(rows, tokenized, scores, strict=True):
            if score <= 0:
                continue
            document_terms = set(document_tokens)
            phrases = matched_phrases(query.phrases, row.content)
            identifiers = [
                term for term in terms if is_identifier(term) and term in document_terms
            ]
            final = round(
                score
                + self._phrase_weight * len(phrases)
                + self._scorer.identifier_bonus * len(identifiers),
                6,
            )
            scored.append((final, row, matched_terms(terms, row.content), phrases))

        scored.sort(key=lambda item: (-item[0], item[1].document_title, item[1].ordinal))
        return [
            _to_hit(
                row,
                score=final,
                method="lexical_bm25",
                sparse_score=final,
                extra_metadata={"matched_terms": matched, "matched_phrases": phrases},
            )
            for final, row, matched, phrases in scored[:limit]
        ]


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
    "PostgresLexicalRetriever",
    "PostgresSparseRetriever",
    "vector_literal",
]

#: Backwards-compatible alias for the previous retriever name.
PostgresSparseRetriever = PostgresLexicalRetriever
