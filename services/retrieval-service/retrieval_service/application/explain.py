"""Result explainability built only from observed retrieval evidence.

The explanation never guesses. Every sentence is derived from a score, a matched
term, a filter or a parent link that really exists on the hit.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from nexus_common.time import to_iso

from retrieval_service.application.interfaces import SearchHit


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


def temporal_facts(hit: SearchHit) -> dict[str, Any]:
    """Keep the three time sources clearly apart.

    ``uploaded_at`` is when the file was uploaded, ``version_created_at`` is when
    the stored version was created, and ``file_modified_at`` is the file's own
    modification property from its metadata. None of them is a content date, and
    this platform does not invent effective dates.
    """
    return {
        "uploaded_at": to_iso(hit.uploaded_at) if isinstance(hit.uploaded_at, datetime) else None,
        "version_created_at": to_iso(hit.version_created_at)
        if isinstance(hit.version_created_at, datetime)
        else None,
        "file_modified_at": hit.file_modified_at,
        "content_dates": [],
        "note": (
            "file_modified_at comes from the uploaded file's properties; "
            "content dates are not extracted, so none are reported"
        ),
    }


def _reason(hit: SearchHit, *, rank: int) -> str:
    parts: list[str] = []
    if hit.dense_score is not None:
        parts.append(f"cosine similarity {hit.dense_score:.3f}")
    if hit.sparse_score is not None:
        matched = hit.metadata.get("matched_terms") or []
        detail = f"BM25 score {hit.sparse_score:.3f}"
        if matched:
            detail += f" on {len(matched)} matched term(s)"
        parts.append(detail)
    if hit.rrf_score is not None:
        parts.append(f"fused rank score {hit.rrf_score:.4f}")
    if hit.rerank_score is not None:
        parts.append(f"reranker score {hit.rerank_score:.3f}")
    if hit.parent_content:
        parts.append("parent section attached for context")
    if not parts:
        parts.append("returned by the configured retrieval strategy")
    return f"Rank {rank}: " + "; ".join(parts) + "."


def explain_hit(
    hit: SearchHit,
    *,
    rank: int,
    strategy: str,
    reranked: bool,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    explanation: dict[str, Any] = {
        "rank": rank,
        "strategy": strategy,
        "retrieval_method": hit.retrieval_method,
        "dense_score": _round(hit.dense_score),
        "lexical_score": _round(hit.sparse_score),
        "rrf_score": _round(hit.rrf_score),
        "rerank_score": _round(hit.rerank_score),
        "reranked": reranked,
        "matched_terms": list(hit.metadata.get("matched_terms") or []),
        "matched_phrases": list(hit.metadata.get("matched_phrases") or []),
        "parent_expanded": bool(hit.parent_content),
        "filters": filters or {},
        "temporal": temporal_facts(hit),
        "reason": _reason(hit, rank=rank),
    }
    return explanation


__all__ = ["explain_hit", "temporal_facts"]
