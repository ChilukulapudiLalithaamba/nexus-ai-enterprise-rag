"""Deterministic, extractive "grounded" answer provider.

This is the default so the platform runs with **no model download and no paid
API**. It does one thing: select the source sentences that best match the
question and return them verbatim with their source markers. It cannot invent
facts because it never generates new text.

It is a baseline, not an LLM. Set ``LLM_PROVIDER=ollama`` for real generative
answers.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass

from nexus_ai_core.providers.base import ChatMessage, LLMProvider, LLMResponse, Usage
from nexus_ai_core.tokens import count_tokens

INSUFFICIENT_CONTEXT = "INSUFFICIENT_CONTEXT"

_SOURCE_HEADER = re.compile(r"^\[(?P<id>\d+)\]\s*(?P<rest>.*)$", re.DOTALL)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[a-z0-9]+")

_STOPWORDS = frozenset(
    ["a", "an", "and", "are", "as", "at", "be", "been", "by", "for", "from", "has", "have", "how", "i", "if", "in", "into", "is", "it", "its", "of", "on", "or", "that", "the", "their", "there", "these", "this", "to", "was", "were", "what", "when", "where", "which", "who", "why", "will", "with", "you", "your"]
)


@dataclass(frozen=True)
class _Source:
    marker: int
    text: str


def _terms(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS and len(word) > 1}


class ExtractiveGroundedProvider(LLMProvider):
    """Sentence-selection baseline over the numbered SOURCES block."""

    name = "extractive"
    is_remote = False

    def __init__(self, model: str = "extractive-baseline", *, max_sentences: int = 4) -> None:
        super().__init__(model)
        self.max_sentences = max_sentences

    @staticmethod
    def _parse_sources(text: str) -> tuple[list[_Source], str]:
        """Split a rendered prompt into sources and the question."""
        sources: list[_Source] = []
        question = ""
        in_sources = False
        buffer: list[str] = []
        current: _Source | None = None

        def flush() -> None:
            nonlocal current
            if current is not None:
                merged = " ".join(line.strip() for line in buffer if line.strip())
                if merged:
                    sources.append(_Source(marker=current.marker, text=merged))
            buffer.clear()
            current = None

        for line in text.splitlines():
            stripped = line.strip()
            if stripped.upper().startswith("SOURCES:"):
                in_sources = True
                continue
            if stripped.upper().startswith("QUESTION:"):
                flush()
                question = stripped[len("QUESTION:") :].strip()
                in_sources = False
                continue
            if not in_sources:
                continue
            match = _SOURCE_HEADER.match(stripped)
            if match:
                flush()
                current = _Source(marker=int(match.group("id")), text=match.group("rest"))
                buffer.append(match.group("rest"))
            elif current is not None and stripped:
                buffer.append(stripped)
        flush()
        if not question:
            question = text.strip()
        return sources, question

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> LLMResponse:
        started = time.perf_counter()
        prompt = messages[-1].content if messages else ""
        sources, question = self._parse_sources(prompt)
        question_terms = _terms(question)

        scored: list[tuple[float, int, int, str]] = []
        for source in sources:
            for position, sentence in enumerate(_SENTENCE_SPLIT.split(source.text)):
                clean = sentence.strip()
                if len(clean) < 20:
                    continue
                overlap = len(_terms(clean) & question_terms)
                if overlap == 0:
                    continue
                density = overlap / (len(_terms(clean)) or 1)
                scored.append((overlap + density, source.marker, position, clean))

        if not scored:
            return LLMResponse(
                text=INSUFFICIENT_CONTEXT,
                model=self.model,
                provider=self.name,
                usage=Usage(prompt_tokens=count_tokens(prompt), completion_tokens=0),
                finish_reason="insufficient_context",
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
            )

        scored.sort(key=lambda item: (-item[0], item[1], item[2]))
        chosen: list[tuple[int, int, str]] = []
        seen: set[str] = set()
        budget = max_tokens
        for _score, marker, position, sentence in scored:
            if len(chosen) >= self.max_sentences:
                break
            key = sentence.lower()
            if key in seen:
                continue
            cost = count_tokens(sentence) + 4
            if cost > budget:
                continue
            seen.add(key)
            chosen.append((marker, position, sentence))
            budget -= cost

        chosen.sort(key=lambda item: (item[0], item[1]))
        answer = " ".join(f"[{marker}] {sentence}" for marker, _pos, sentence in chosen)
        return LLMResponse(
            text=answer,
            model=self.model,
            provider=self.name,
            usage=Usage(
                prompt_tokens=count_tokens(prompt), completion_tokens=count_tokens(answer)
            ),
            finish_reason="stop",
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )


__all__ = ["INSUFFICIENT_CONTEXT", "ExtractiveGroundedProvider"]
