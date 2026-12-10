"""Query processing.

Rewriting is deterministic by default (no model call, no cost). A model-based
rewriter can be added behind :class:`QueryRewriter` later.
"""

from __future__ import annotations

import re
from typing import Protocol

from nexus_common.text import collapse_whitespace

_LEADING_FILLER = re.compile(
    r"^(?:(?:hey|hi|hello|please|kindly|so|ok|okay|now)[,!\s]+)+", re.IGNORECASE
)
_POLITE_PREFIX = re.compile(
    r"^(?:can|could|would|will)\s+you\s+(?:(?:please\s+)?(?:tell|show|explain|give|help)\s+me\s+)?",
    re.IGNORECASE,
)
_SENTENCE_TAIL = re.compile(r"\s*(?:thanks|thank you|please)[.!?]*\s*$", re.IGNORECASE)
MAX_QUERY_CHARS = 500


class QueryRewriter(Protocol):
    name: str

    async def rewrite(self, question: str, *, history: list[str] | None = None) -> str: ...


class PassthroughRewriter:
    name = "passthrough"

    async def rewrite(self, question: str, *, history: list[str] | None = None) -> str:
        return collapse_whitespace(question)


class RuleBasedRewriter:
    """Removes conversational filler from the query; keeps domain terms intact."""

    name = "rule_based"

    async def rewrite(self, question: str, *, history: list[str] | None = None) -> str:
        cleaned = collapse_whitespace(question)
        cleaned = _LEADING_FILLER.sub("", cleaned)
        cleaned = _POLITE_PREFIX.sub("", cleaned)
        cleaned = _SENTENCE_TAIL.sub("", cleaned)
        cleaned = cleaned.strip(" ?!.") or collapse_whitespace(question)
        if len(cleaned) > MAX_QUERY_CHARS:
            cleaned = cleaned[:MAX_QUERY_CHARS].rsplit(" ", 1)[0]
        return cleaned


def build_rewriter(mode: str = "rule_based") -> QueryRewriter:
    if mode in ("none", "passthrough", ""):
        return PassthroughRewriter()
    return RuleBasedRewriter()


__all__ = [
    "PassthroughRewriter",
    "QueryRewriter",
    "RuleBasedRewriter",
    "build_rewriter",
]
