"""Parent-child expansion.

Phase 3 can store a small child chunk for precise matching and a larger parent
chunk for context. Retrieval ranks children, then this module attaches the
parent text. The lookup is tenant-scoped and limited to the current version, so
expansion can never read a chunk the caller may not see.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from document_service.infrastructure.models import Document, DocumentChunk, DocumentVersion
from nexus_common.db.session import Database
from nexus_common.enums import DocumentStatus

from retrieval_service.application.interfaces import SearchHit

DEFAULT_MAX_PARENT_CHARS = 4000


async def load_parent_chunks(
    database: Database,
    *,
    parent_ids: Sequence[UUID],
    organization_id: UUID,
    workspace_id: UUID,
) -> dict[UUID, str]:
    """Return parent chunk text for the authorised workspace only."""
    if not parent_ids:
        return {}
    statement = (
        sa.select(DocumentChunk.id, DocumentChunk.content)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.document_version_id)
        .where(
            DocumentChunk.id.in_(list(parent_ids)),
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.workspace_id == workspace_id,
            DocumentChunk.is_parent.is_(True),
            Document.deleted_at.is_(None),
            Document.status != DocumentStatus.ARCHIVED,
            DocumentVersion.is_current.is_(True),
        )
    )
    async with database.read_only() as session:
        rows = (await session.execute(statement)).all()
    return {row.id: row.content for row in rows}


async def expand_parents(
    database: Database,
    hits: list[SearchHit],
    *,
    organization_id: UUID,
    workspace_id: UUID,
    max_parent_chars: int = DEFAULT_MAX_PARENT_CHARS,
    limit: int | None = None,
) -> list[SearchHit]:
    """Attach parent context and suppress children of the same parent.

    A child keeps its own text and score (precise relevance); the parent text is
    added as ``parent_content`` and in ``metadata``. Only the best-ranked child of
    one parent is kept when expansion is on, because the parent context is now
    identical for all of them.
    """
    if not hits:
        return []
    if max_parent_chars < 1:
        raise ValueError("max_parent_chars must be positive")

    parent_ids = [hit.parent_chunk_id for hit in hits if hit.parent_chunk_id]
    parents = await load_parent_chunks(
        database,
        parent_ids=parent_ids,
        organization_id=organization_id,
        workspace_id=workspace_id,
    )

    expanded: list[SearchHit] = []
    seen_parents: set[UUID] = set()
    for hit in hits:
        parent_id = hit.parent_chunk_id
        parent_text = parents.get(parent_id) if parent_id else None
        if parent_id is not None and parent_id in seen_parents:
            # Same parent context as an earlier, better-ranked child.
            continue
        if parent_id is not None:
            seen_parents.add(parent_id)
        if parent_text:
            parent_text = parent_text[:max_parent_chars]
        expanded.append(
            hit.with_parent(parent_id=parent_id, parent_content=parent_text)
            if parent_text
            else hit
        )
        if limit is not None and len(expanded) >= limit:
            break
    return expanded


__all__ = ["DEFAULT_MAX_PARENT_CHARS", "expand_parents", "load_parent_chunks"]
