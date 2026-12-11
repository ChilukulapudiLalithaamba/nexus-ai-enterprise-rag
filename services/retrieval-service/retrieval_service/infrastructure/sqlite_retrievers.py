"""Portable retrievers for SQLite (local development and CI).

They give the same interfaces and the same result shape as the PostgreSQL
retrievers, but scoring happens in Python over a bounded candidate window. That
is fine for a laptop-sized corpus and is **not** an ANN index; the production
path is pgvector.

Dense: exact cosine similarity over stored embeddings.
Lexical: BM25 over the candidate window (see ``application/bm25.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion
from embedding_service.infrastructure.models import ChunkEmbedding
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.hashing import cosine_similarity
from nexus_common.db.session import Database
from nexus_common.enums import DocumentStatus
from sqlalchemy import select

from retrieval_service.application.bm25 import (
    Bm25Scorer,
    is_identifier,
    matched_phrases,
    matched_terms,
    query_terms,
    tokenize,
)
from retrieval_service.application.filters import sqlalchemy_conditions
from retrieval_service.application.interfaces import SearchHit, SearchQuery

MAX_CANDIDATES = 2000


@dataclass(frozen=True)
class _Candidate:
    chunk_id: UUID
    document_id: UUID
    document_title: str
    content: str
    ordinal: int
    page_number: int | None
    embedding: list[float] | None
    metadata: dict[str, Any] = field(default_factory=dict)
    document_version: int | None = None
    parent_chunk_id: UUID | None = None
    section_heading: str | None = None
    is_parent: bool = False
    uploaded_at: datetime | None = None
    version_created_at: datetime | None = None
    file_modified_at: str | None = None

    def to_hit(
        self,
        *,
        score: float,
        method: str,
        dense_score: float | None = None,
        sparse_score: float | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> SearchHit:
        return SearchHit(
            chunk_id=self.chunk_id,
            document_id=self.document_id,
            document_title=self.document_title,
            content=self.content,
            ordinal=self.ordinal,
            page_number=self.page_number,
            score=score,
            dense_score=dense_score,
            sparse_score=sparse_score,
            metadata={**self.metadata, **(extra_metadata or {})},
            document_version=self.document_version,
            parent_chunk_id=self.parent_chunk_id,
            section_heading=self.section_heading,
            is_parent=self.is_parent,
            retrieval_method=method,
            uploaded_at=self.uploaded_at,
            version_created_at=self.version_created_at,
            file_modified_at=self.file_modified_at,
        )


def _file_modified_at(metadata: dict[str, Any] | None) -> str | None:
    original = (metadata or {}).get("original") or {}
    value = original.get("modified_at")
    return str(value) if value else None


async def _load_candidates(
    database: Database,
    query: SearchQuery,
    *,
    limit: int = MAX_CANDIDATES,
    require_embedding: bool = False,
    embedding_scope: tuple[str, str, int] | None = None,
) -> list[_Candidate]:
    conditions: list[Any] = [
        DocumentChunk.organization_id == query.organization_id,
        DocumentChunk.workspace_id == query.workspace_id,
        Document.deleted_at.is_(None),
        Document.status != DocumentStatus.ARCHIVED,
        *sqlalchemy_conditions(query.filters),
    ]
    if require_embedding:
        conditions.append(DocumentChunk.embedding.is_not(None))

    statement = (
        select(
            DocumentChunk,
            Document.title,
            Document.mime_type,
            Document.created_at,
            Document.doc_metadata,
            DocumentVersion.version,
            DocumentVersion.created_at,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.document_version_id)
    )
    if embedding_scope is not None:
        # Only vectors produced by the configured model take part in dense
        # search. A model or dimension change therefore cannot mix vectors; the
        # workspace must be re-indexed first.
        statement = statement.join(
            ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.id
        ).where(
            ChunkEmbedding.embedding_model == embedding_scope[0],
            ChunkEmbedding.embedding_model_version == embedding_scope[1],
            ChunkEmbedding.embedding_dimension == embedding_scope[2],
        )
    statement = (
        statement.where(*conditions)
        .order_by(DocumentChunk.created_at.desc())
        .limit(max(1, limit))
    )
    async with database.read_only() as session:
        rows = (await session.execute(statement)).all()
        return [
            _Candidate(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_title=title,
                content=chunk.content,
                ordinal=chunk.ordinal,
                page_number=chunk.page_number,
                embedding=chunk.embedding,
                metadata={
                    **(chunk.chunk_metadata or {}),
                    "mime_type": mime_type,
                    "section": chunk.section,
                    "chapter": chunk.section,
                },
                document_version=version_number,
                parent_chunk_id=chunk.parent_chunk_id,
                section_heading=chunk.section_heading,
                is_parent=chunk.is_parent,
                uploaded_at=uploaded_at,
                version_created_at=version_created_at,
                file_modified_at=_file_modified_at(doc_metadata),
            )
            for chunk, title, mime_type, uploaded_at, doc_metadata, version_number, version_created_at in rows
        ]


class SqliteDenseRetriever:
    """Exact cosine similarity over stored vectors."""

    name = "sqlite_cosine"

    def __init__(self, database: Database, embeddings: EmbeddingProvider) -> None:
        self._database = database
        self._embeddings = embeddings

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        vector = await self._embeddings.embed_query(query.text)
        candidates = await _load_candidates(
            self._database,
            query,
            require_embedding=True,
            embedding_scope=(
                self._embeddings.model,
                self._embeddings.version,
                self._embeddings.dimensions,
            ),
        )
        threshold = query.min_dense_score
        scored: list[tuple[float, _Candidate]] = []
        for candidate in candidates:
            score = cosine_similarity(vector, candidate.embedding or [])
            if score <= 0:
                continue
            if threshold is not None and score < threshold:
                continue
            scored.append((score, candidate))
        scored.sort(key=lambda item: (-item[0], item[1].document_title, item[1].ordinal))
        return [
            candidate.to_hit(
                score=round(score, 6), method="dense", dense_score=round(score, 6)
            )
            for score, candidate in scored[:limit]
        ]


class SqliteLexicalRetriever:
    """BM25 over the candidate window, with exact-phrase and identifier bonuses."""

    name = "sqlite_bm25"

    def __init__(
        self,
        database: Database,
        *,
        k1: float = 1.2,
        b: float = 0.75,
        phrase_weight: float = 0.2,
        candidate_limit: int = MAX_CANDIDATES,
    ) -> None:
        self._database = database
        self._scorer = Bm25Scorer(k1=k1, b=b)
        self._phrase_weight = max(0.0, phrase_weight)
        self._candidate_limit = max(1, candidate_limit)

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        terms = query.terms or tuple(query_terms(query.text))
        if not terms:
            return []
        candidates = await _load_candidates(
            self._database,
            query,
            limit=min(self._candidate_limit, query.candidate_limit or self._candidate_limit),
        )
        if not candidates:
            return []

        tokenized = [tokenize(candidate.content) for candidate in candidates]
        scores = self._scorer.score_corpus(list(terms), tokenized)
        scored: list[tuple[float, _Candidate, list[str], list[str]]] = []
        for candidate, document_tokens, score in zip(candidates, tokenized, scores, strict=True):
            if score <= 0:
                continue
            document_terms = set(document_tokens)
            phrases = matched_phrases(query.phrases, candidate.content)
            identifiers = [
                term for term in terms if is_identifier(term) and term in document_terms
            ]
            final = round(
                score
                + self._phrase_weight * len(phrases)
                + self._scorer.identifier_bonus * len(identifiers),
                6,
            )
            scored.append(
                (
                    final,
                    candidate,
                    matched_terms(terms, candidate.content),
                    phrases,
                )
            )

        scored.sort(key=lambda item: (-item[0], item[1].document_title, item[1].ordinal))
        return [
            candidate.to_hit(
                score=final,
                method="lexical_bm25",
                sparse_score=final,
                extra_metadata={"matched_terms": matched, "matched_phrases": phrases},
            )
            for final, candidate, matched, phrases in scored[:limit]
        ]


__all__ = [
    "MAX_CANDIDATES",
    "SqliteDenseRetriever",
    "SqliteLexicalRetriever",
    "SqliteSparseRetriever",
]

#: Backwards-compatible alias: the old name described the implementation, not the score.
SqliteSparseRetriever = SqliteLexicalRetriever
