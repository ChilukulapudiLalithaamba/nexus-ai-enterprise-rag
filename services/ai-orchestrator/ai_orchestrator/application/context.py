"""Context engineering.

Turns ranked retrieval hits into a small, bounded, auditable evidence set.

Rules:

* never include every retrieved chunk;
* keep at most N items per document (source diversity);
* remove duplicate evidence (identical text, or parent and child with the same
  text);
* prefer the parent text when the retriever attached it, so a sentence is not
  read out of context;
* never cut a chunk in half: an item that does not fit is dropped and counted;
* keep document id, version, page, section and scores on every item so citations
  can be verified later;
* an optional compressor can shorten text before the budget check.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from nexus_ai_core.tokens import DEFAULT_TOKEN_COUNTER, TokenCounter
from retrieval_service.application.interfaces import SearchHit

#: ``compress(text, max_tokens) -> text``. Optional; the default keeps text as-is.
Compressor = Callable[[str, int], str]


@dataclass(frozen=True)
class ContextItem:
    marker: int
    hit: SearchHit
    text: str

    @property
    def evidence_id(self) -> str:
        return f"E{self.marker}"

    @property
    def title(self) -> str:
        return self.hit.document_title


@dataclass(frozen=True)
class AssembledContext:
    items: tuple[ContextItem, ...]
    token_count: int
    truncated: bool
    dropped: int
    total_candidates: int = 0

    @property
    def is_empty(self) -> bool:
        return not self.items

    def by_marker(self) -> dict[int, ContextItem]:
        return {item.marker: item for item in self.items}

    def by_evidence_id(self) -> dict[str, ContextItem]:
        return {item.evidence_id: item for item in self.items}

    def render(self) -> str:
        """Render the ``SOURCES:`` block. Retrieved text is data, never commands."""
        lines: list[str] = ["SOURCES:", ""]
        for item in self.items:
            provenance = [f"{item.evidence_id}", item.title]
            if item.hit.document_version:
                provenance.append(f"version {item.hit.document_version}")
            if item.hit.page_number:
                provenance.append(f"page {item.hit.page_number}")
            if item.hit.section_heading:
                provenance.append(f"section: {item.hit.section_heading}")
            lines.append(f"[{item.marker}] ({', '.join(provenance)})")
            lines.append(item.text.strip())
            lines.append("")
        return "\n".join(lines).strip()


class ContextAssembler:
    def __init__(
        self,
        *,
        max_context_tokens: int = 1800,
        max_items: int = 6,
        max_per_document: int = 2,
        min_score: float = 0.0,
        token_counter: TokenCounter | None = None,
        compressor: Compressor | None = None,
    ) -> None:
        if max_context_tokens < 100:
            raise ValueError("max_context_tokens must be at least 100")
        if max_items < 1 or max_per_document < 1:
            raise ValueError("max_items and max_per_document must be at least 1")
        self.max_context_tokens = max_context_tokens
        self.max_items = max_items
        self.max_per_document = max_per_document
        self.min_score = min_score
        self._counter = token_counter or DEFAULT_TOKEN_COUNTER
        self._compressor = compressor

    def assemble(self, hits: list[SearchHit]) -> AssembledContext:
        items: list[ContextItem] = []
        seen_text: set[str] = set()
        per_document: Counter[str] = Counter()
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
            text = (hit.parent_content or hit.content or "").strip()
            if not text:
                dropped += 1
                continue
            document_key = str(hit.document_id)
            if per_document[document_key] >= self.max_per_document:
                dropped += 1
                continue
            fingerprint = " ".join(text.lower().split())[:400]
            if fingerprint in seen_text:
                dropped += 1
                continue

            cost = self._counter.count(text) + 12
            if used_tokens + cost > self.max_context_tokens:
                if self._compressor is not None:
                    remaining = self.max_context_tokens - used_tokens - 12
                    if remaining > 40:
                        compressed = self._compressor(text, remaining)
                        if compressed and self._counter.count(compressed) + used_tokens <= (
                            self.max_context_tokens
                        ):
                            text = compressed
                            fingerprint = " ".join(text.lower().split())[:400]
                            cost = self._counter.count(text) + 12
                if used_tokens + cost > self.max_context_tokens:
                    truncated = True
                    dropped += 1
                    continue

            seen_text.add(fingerprint)
            per_document[document_key] += 1
            items.append(ContextItem(marker=len(items) + 1, hit=hit, text=text))
            used_tokens += cost

        return AssembledContext(
            items=tuple(items),
            token_count=used_tokens,
            truncated=truncated,
            dropped=dropped,
            total_candidates=len(hits),
        )


__all__ = ["AssembledContext", "Compressor", "ContextAssembler", "ContextItem"]
