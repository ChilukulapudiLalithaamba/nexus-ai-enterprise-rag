"""Provider-independent LLM interface."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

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
    """Interface every chat-completion backend implements.

    Providers expose completion, optional streaming, model discovery and a
    capability description. Nothing here knows about HTTP or API keys.
    """

    name: ClassVar[str] = "base"
    #: True when the provider calls a remote/local model server (health pings it).
    is_remote: ClassVar[bool] = False
    supports_streaming: ClassVar[bool] = False
    supports_json_mode: ClassVar[bool] = False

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

    async def astream(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> AsyncIterator[str]:
        """Yield answer text in pieces. Providers without native streaming
        yield the complete answer once, so callers do not need two code paths."""
        response = await self.complete(
            messages, temperature=temperature, max_tokens=max_tokens, stop=stop
        )
        if response.text:
            yield response.text

    async def complete_json(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> tuple[dict[str, Any] | None, LLMResponse]:
        """Request one JSON object. Returns ``None`` when the model did not
        produce parseable JSON; callers must treat that as a failure, not as an
        empty answer."""
        instruction = ChatMessage(
            role="user",
            content="Respond with one JSON object only. No prose and no code fences.",
        )
        response = await self.complete(
            [*messages, instruction], temperature=temperature, max_tokens=max_tokens
        )
        return extract_json_object(response.text), response

    async def health(self) -> bool:
        """Return ``True`` when the provider can serve requests."""
        return True

    async def model_available(self) -> bool:
        """Return ``True`` when the configured model is present."""
        return await self.health()

    async def list_models(self) -> list[str]:
        """Return model names the backend can serve."""
        return [self.model]

    def capabilities(self) -> dict[str, object]:
        return {
            "provider": self.name,
            "model": self.model,
            "streaming": self.supports_streaming,
            "json_mode": self.supports_json_mode,
            "remote": self.is_remote,
        }

    def describe(self) -> dict[str, object]:
        return {"provider": self.name, "model": self.model}


_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Return the first JSON object in *text*, or ``None``."""
    candidate = (text or "").strip()
    if candidate.startswith("```"):
        candidate = candidate.strip("`")
        if candidate.lower().startswith("json"):
            candidate = candidate[4:]
    match = _JSON_OBJECT.search(candidate)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except (TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


__all__ = [
    "ChatMessage",
    "ChatRole",
    "LLMProvider",
    "LLMResponse",
    "Usage",
    "extract_json_object",
]
