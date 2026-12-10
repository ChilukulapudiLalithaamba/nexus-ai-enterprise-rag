"""Ollama chat provider (local models over HTTP, no API key)."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx
from nexus_ai_core.exceptions import (
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_ai_core.providers.base import ChatMessage, LLMProvider, LLMResponse, Usage
from nexus_ai_core.tokens import count_tokens


class OllamaLLMProvider(LLMProvider):
    """Calls ``POST {base_url}/api/chat`` with ``stream: false``."""

    name = "ollama"
    is_remote = True

    def __init__(
        self,
        model: str = "llama3.2:3b",
        *,
        base_url: str = "http://localhost:11434",
        timeout_seconds: float = 120.0,
    ) -> None:
        super().__init__(model)
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if stop:
            payload["options"]["stop"] = list(stop)

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout_seconds) as client:
                response = await client.post("/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Ollama did not respond in time.", details={"model": self.model}
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "Ollama is not reachable. Start it with `ollama serve`.",
                details={"base_url": self.base_url},
            ) from exc

        if response.status_code == 404:
            raise ModelNotFoundError(
                f"Model '{self.model}' is not pulled in Ollama.",
                details={"model": self.model, "hint": f"ollama pull {self.model}"},
            )
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                "Ollama returned an error.",
                details={"status_code": response.status_code, "body": response.text[:300]},
            )

        body = response.json()
        text = str(body.get("message", {}).get("content", "")).strip()
        usage = Usage(
            prompt_tokens=int(body.get("prompt_eval_count") or count_tokens(
                "".join(m.content for m in messages)
            )),
            completion_tokens=int(body.get("eval_count") or count_tokens(text)),
        )
        return LLMResponse(
            text=text,
            model=self.model,
            provider=self.name,
            usage=usage,
            finish_reason=str(body.get("done_reason") or "stop"),
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=3.0) as client:
                response = await client.get("/api/tags")
            return response.status_code == 200
        except httpx.HTTPError:
            return False


__all__ = ["OllamaLLMProvider"]
