"""Context assembly.

Turns ranked retrieval hits into a bounded, numbered source block. Deduplicates
identical text, enforces a token budget and records what was dropped so the
answer can report honestly how much evidence was available.
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus_ai_core.tokens import DEFAULT_TOKEN_COUNTER, TokenCounter
from retrieval_service.application.interfaces import SearchHit


@dataclass(frozen=True)
class ContextItem:
    marker: int
    hit: SearchHit

    @property
    def title(self) -> str:
        return self.hit.document_title


@dataclass(frozen=True)
class AssembledContext:
    items: tuple[ContextItem, ...]
    token_count: int
    truncated: bool
    dropped: int

    @property
    def is_empty(self) -> bool:
        return not self.items

    def by_marker(self) -> dict[int, ContextItem]:
        return {item.marker: item for item in self.items}

    def render(self) -> str:
        """Render the ``SOURCES:`` block consumed by the prompt builder."""
        lines: list[str] = ["SOURCES:"]
        for item in self.items:
            provenance = item.title
            if item.hit.page_number:
                provenance = f"{provenance}, page {item.hit.page_number}"
            lines.append(f"[{item.marker}] ({provenance})")
            lines.append(item.hit.content.strip())
            lines.append("")
        return "\n".join(lines).strip()


class ContextAssembler:
    def __init__(
        self,
        *,
        max_context_tokens: int = 1800,
        max_items: int = 8,
        min_score: float = 0.0,
        token_counter: TokenCounter | None = None,
    ) -> None:
        if max_context_tokens < 100:
            raise ValueError("max_context_tokens must be at least 100")
        self.max_context_tokens = max_context_tokens
        self.max_items = max_items
        self.min_score = min_score
        self._counter = token_counter or DEFAULT_TOKEN_COUNTER

    def assemble(self, hits: list[SearchHit]) -> AssembledContext:
        items: list[ContextItem] = []
        seen_content: set[str] = set()
        used_tokens = 0
        dropped = 0
        truncated = False

        for hit in hits:
            if len(items) >= self.max_items:
                dropped += 1
                continue
            if hit.score < self.min_score:
                dropped += 1
                continue
            fingerprint = " ".join(hit.content.lower().split())[:400]
            if fingerprint in seen_content:
                dropped += 1
                continue
            cost = self._counter.count(hit.content) + 8
            if used_tokens + cost > self.max_context_tokens:
                truncated = True
                dropped += 1
                continue
            seen_content.add(fingerprint)
            items.append(ContextItem(marker=len(items) + 1, hit=hit))
            used_tokens += cost

        return AssembledContext(
            items=tuple(items),
            token_count=used_tokens,
            truncated=truncated,
            dropped=dropped,
        )


__all__ = ["AssembledContext", "ContextAssembler", "ContextItem"]
