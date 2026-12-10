"""Portable retrievers for SQLite (local development and CI).

They give the same interfaces and the same result shape as the PostgreSQL
retrievers, but scoring happens in Python over a bounded candidate window. That
is fine for a laptop-sized corpus and is **not** an ANN index; the production
path is pgvector.

Dense: exact cosine similarity over stored embeddings.
Sparse: BM25-style lexical scoring (k1=1.2, b=0.75) computed over the candidates.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from document_service.infrastructure.models import Document, DocumentChunk
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.hashing import cosine_similarity
from nexus_common.db.session import Database
from nexus_contracts.retrieval import RetrievalFilters
from sqlalchemy import select

from retrieval_service.application.interfaces import SearchHit, SearchQuery

MAX_CANDIDATES = 2000
_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "in", "is", "it", "its", "of", "on", "or", "that", "the", "to", "was", "were", "what", "when", "where", "which", "who", "why", "will", "with"]
)


@dataclass(frozen=True)
class _Candidate:
    chunk_id: UUID
    document_id: UUID
    document_title: str
    content: str
    ordinal: int
    page_number: int | None
    embedding: list[float] | None
    metadata: dict

    def to_hit(self, *, score: float) -> SearchHit:
        return SearchHit(
            chunk_id=self.chunk_id,
            document_id=self.document_id,
            document_title=self.document_title,
            content=self.content,
            ordinal=self.ordinal,
            page_number=self.page_number,
            score=score,
            metadata={**self.metadata, "backend": "sqlite"},
        )


def tokens(text: str) -> list[str]:
    return [token for token in _TOKEN.findall(text.lower()) if token not in _STOPWORDS]


def _parse_timestamp(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    return datetime.fromisoformat(normalized)


async def _load_candidates(
    database: Database,
    query: SearchQuery,
    *,
    limit: int = MAX_CANDIDATES,
    require_embedding: bool = False,
) -> list[_Candidate]:
    filters: list = [
        DocumentChunk.organization_id == query.organization_id,
        DocumentChunk.workspace_id == query.workspace_id,
        Document.deleted_at.is_(None),
    ]
    api_filters: RetrievalFilters = query.filters
    if api_filters.document_ids:
        filters.append(DocumentChunk.document_id.in_(api_filters.document_ids))
    if api_filters.mime_types:
        filters.append(Document.mime_type.in_(api_filters.mime_types))
    if api_filters.uploaded_after:
        filters.append(Document.created_at >= _parse_timestamp(api_filters.uploaded_after))
    if require_embedding:
        filters.append(DocumentChunk.embedding.is_not(None))

    statement = (
        select(DocumentChunk, Document.title, Document.mime_type)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*filters)
        .order_by(DocumentChunk.created_at.desc())
        .limit(limit)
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
                metadata={**(chunk.chunk_metadata or {}), "mime_type": mime_type},
            )
            for chunk, title, mime_type in rows
        ]


class SqliteDenseRetriever:
    name = "sqlite_cosine"

    def __init__(self, database: Database, embeddings: EmbeddingProvider) -> None:
        self._database = database
        self._embeddings = embeddings

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        vector = await self._embeddings.embed_query(query.text)
        candidates = await _load_candidates(self._database, query, require_embedding=True)
        scored = [
            (
                cosine_similarity(vector, candidate.embedding or []),
                candidate,
            )
            for candidate in candidates
        ]
        scored.sort(key=lambda item: (-item[0], item[1].document_title, item[1].ordinal))
        return [
            candidate.to_hit(score=round(score, 6))
            for score, candidate in scored[:limit]
            if score > 0
        ]


class SqliteSparseRetriever:
    name = "sqlite_bm25"

    def __init__(self, database: Database) -> None:
        self._database = database

    async def retrieve(self, query: SearchQuery, *, limit: int) -> list[SearchHit]:
        query_terms = set(tokens(query.text))
        if not query_terms:
            return []
        candidates = await _load_candidates(self._database, query)
        if not candidates:
            return []

        tokenised = [tokens(candidate.content) for candidate in candidates]
        lengths = [len(doc) for doc in tokenised]
        average_length = sum(lengths) / len(lengths) if lengths else 0.0
        document_frequency = {
            term: sum(1 for doc in tokenised if term in doc) for term in query_terms
        }
        total_documents = len(candidates)
        k1, b = 1.2, 0.75

        scored: list[tuple[float, _Candidate]] = []
        for candidate, doc_tokens, length in zip(candidates, tokenised, lengths, strict=True):
            if not doc_tokens:
                continue
            frequencies: dict[str, int] = {}
            for token in doc_tokens:
                if token in query_terms:
                    frequencies[token] = frequencies.get(token, 0) + 1
            if not frequencies:
                continue
            score = 0.0
            normalization = k1 * (1 - b + b * (length / (average_length or 1.0)))
            for term, frequency in frequencies.items():
                df = document_frequency.get(term, 0)
                idf = math.log(1 + (total_documents - df + 0.5) / (df + 0.5))
                score += idf * (frequency * (k1 + 1)) / (frequency + normalization)
            if score > 0:
                scored.append((score, candidate))

        scored.sort(key=lambda item: (-item[0], item[1].document_title, item[1].ordinal))
        return [
            candidate.to_hit(score=round(score, 6)) for score, candidate in scored[:limit]
        ]


__all__ = ["SqliteDenseRetriever", "SqliteSparseRetriever", "tokens"]
