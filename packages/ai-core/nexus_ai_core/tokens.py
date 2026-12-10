"""Token counting abstraction.

A real tokenizer needs the model's vocabulary. Downloading one is exactly what
this project avoids by default, so the default counter is a heuristic
(≈4 characters per token for English prose). It is used only for budget
decisions, never for billing.
"""

from __future__ import annotations

import math
from typing import Protocol


class TokenCounter(Protocol):
    def count(self, text: str) -> int: ...

    def truncate(self, text: str, max_tokens: int) -> str: ...


class HeuristicTokenCounter:
    """Approximate counter: 4 characters per token, with a word-count floor."""

    chars_per_token: int = 4

    def count(self, text: str) -> int:
        if not text:
            return 0
        return max(1, math.ceil(len(text) / self.chars_per_token))

    def truncate(self, text: str, max_tokens: int) -> str:
        if max_tokens <= 0 or not text:
            return ""
        limit = max_tokens * self.chars_per_token
        if len(text) <= limit:
            return text
        return text[:limit].rsplit(" ", 1)[0]


DEFAULT_TOKEN_COUNTER: TokenCounter = HeuristicTokenCounter()


def count_tokens(text: str) -> int:
    return DEFAULT_TOKEN_COUNTER.count(text)


__all__ = ["DEFAULT_TOKEN_COUNTER", "HeuristicTokenCounter", "TokenCounter", "count_tokens"]
