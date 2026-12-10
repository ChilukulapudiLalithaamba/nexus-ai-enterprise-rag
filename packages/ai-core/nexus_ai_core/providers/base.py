"""Provider-independent LLM interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import ClassVar, Literal

ChatRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: ChatRole
    content: str


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def as_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    provider: str
    usage: Usage = field(default_factory=Usage)
    finish_reason: str = "stop"
    latency_ms: float = 0.0
    raw: dict[str, object] | None = None


class LLMProvider(ABC):
    """Interface every chat-completion backend implements."""

    name: ClassVar[str] = "base"
    #: True when the provider calls a remote/local model server (health pings it).
    is_remote: ClassVar[bool] = False

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> LLMResponse:
        """Generate a completion for *messages*."""

    async def health(self) -> bool:
        """Return ``True`` when the provider can serve requests."""
        return True

    def describe(self) -> dict[str, object]:
        return {"provider": self.name, "model": self.model}


__all__ = ["ChatMessage", "ChatRole", "LLMProvider", "LLMResponse", "Usage"]
