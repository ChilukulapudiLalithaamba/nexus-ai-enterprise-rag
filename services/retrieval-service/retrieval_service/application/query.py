"""Query preprocessing, understanding and rule-based multi-query generation.

No model is required. The original query is always kept and is always the first
retrieval query. Expansion only re-shapes the same words (keywords, quoted
phrases, decomposed clauses); it never invents synonyms or new facts.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from nexus_common.exceptions import ValidationError

from retrieval_service.application.bm25 import extract_phrases, query_terms

MAX_QUERY_CHARS = 2000
MAX_QUERIES = 4
_WHITESPACE = re.compile(r"\s+")
_CLAUSE_SPLIT = re.compile(r"\s*(?:[;?]|\band\b)\s*", re.IGNORECASE)


@dataclass(frozen=True)
class PreparedQuery:
    """The normalized query plus the facts retrieval needs from it."""

    original: str
    normalized: str
    terms: tuple[str, ...] = ()
    phrases: tuple[str, ...] = ()
    keywords: str = ""
    sub_queries: tuple[str, ...] = field(default_factory=tuple)


def normalize_query(text: str, *, max_chars: int = MAX_QUERY_CHARS) -> str:
    """Collapse whitespace and enforce the hard character limit."""
    collapsed = _WHITESPACE.sub(" ", (text or "").strip())
    if not collapsed:
        raise ValidationError("The search query is empty.", code="empty_query")
    return collapsed[:max_chars]


class QueryPreprocessor:
    """Deterministic query understanding; safe to run on untrusted input."""

    def __init__(self, *, max_chars: int = MAX_QUERY_CHARS, max_queries: int = MAX_QUERIES) -> None:
        if max_chars < 1:
            raise ValueError("max_chars must be positive")
        if max_queries < 1:
            raise ValueError("max_queries must be positive")
        self._max_chars = max_chars
        self._max_queries = max_queries

    def prepare(self, raw: str) -> PreparedQuery:
        normalized = normalize_query(raw, max_chars=self._max_chars)
        terms = tuple(query_terms(normalized))
        phrases = tuple(extract_phrases(normalized))
        keywords = " ".join(terms)
        sub_queries = tuple(self._decompose(normalized, exclude=normalized))
        return PreparedQuery(
            original=raw,
            normalized=normalized,
            terms=terms,
            phrases=phrases,
            keywords=keywords,
            sub_queries=sub_queries,
        )

    def build_queries(self, prepared: PreparedQuery, *, expand: bool = False) -> list[str]:
        """Return the queries to run, original first, without duplicates."""
        queries = [prepared.normalized]
        if not expand:
            return queries
        for candidate in (prepared.keywords, *prepared.sub_queries):
            if candidate and candidate not in queries:
                queries.append(candidate)
            if len(queries) >= self._max_queries:
                break
        return queries[: self._max_queries]

    @staticmethod
    def _decompose(text: str, *, exclude: str) -> list[str]:
        parts = [" ".join(part.split()) for part in _CLAUSE_SPLIT.split(text)]
        return [
            part
            for part in parts
            if part and part != exclude and len(query_terms(part)) >= 2
        ][:2]


#: Optional hook for a local model that rewrites a query into several queries.
ExpansionHook = Callable[[str], Awaitable[list[str]]]


async def expand_with_hook(
    hook: ExpansionHook | None, prepared: PreparedQuery, *, limit: int
) -> list[str]:
    """Run an optional model-based expansion, ignoring failures and junk."""
    if hook is None:
        return []
    try:
        candidates = await hook(prepared.normalized)
    except Exception:
        return []
    results: list[str] = []
    for candidate in candidates or []:
        if not isinstance(candidate, str):
            continue
        cleaned = " ".join(candidate.split())[:MAX_QUERY_CHARS]
        if cleaned and cleaned not in results and cleaned != prepared.normalized:
            results.append(cleaned)
        if len(results) >= limit:
            break
    return results


__all__ = [
    "MAX_QUERIES",
    "MAX_QUERY_CHARS",
    "ExpansionHook",
    "PreparedQuery",
    "QueryPreprocessor",
    "expand_with_hook",
    "normalize_query",
]
