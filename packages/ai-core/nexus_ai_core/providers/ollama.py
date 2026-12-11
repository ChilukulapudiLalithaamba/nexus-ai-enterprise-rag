"""Ollama chat provider (local models over HTTP, no API key).

Design notes:

* connection timeout and response timeout are separate;
* transient failures (connection reset, timeout, 5xx) are retried with
  exponential backoff; 4xx errors fail immediately;
* the model must be present in ``/api/tags`` before health succeeds;
* streaming uses Ollama's newline-delimited JSON stream;
* usage comes from Ollama when present, otherwise it is estimated.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx
from nexus_ai_core.exceptions import (
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_ai_core.providers.base import (
    ChatMessage,
    LLMProvider,
    LLMResponse,
    Usage,
    extract_json_object,
)
from nexus_ai_core.retry import RetryPolicy, retry_async
from nexus_ai_core.tokens import count_tokens


class _TransientStatus(Exception):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"transient status {status_code}")


class OllamaLLMProvider(LLMProvider):
    """Calls ``POST {base_url}/api/chat`` on a local Ollama server."""

    name = "ollama"
    is_remote = True
    supports_streaming = True
    supports_json_mode = True

    def __init__(
        self,
        model: str = "llama3.2:3b",
        *,
        base_url: str = "http://localhost:11434",
        timeout_seconds: float = 120.0,
        connect_timeout_seconds: float = 5.0,
        max_attempts: int = 2,
        retry_backoff_seconds: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(model)
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.connect_timeout_seconds = connect_timeout_seconds
        self.max_attempts = max(1, max_attempts)
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)
        self._transport = transport

    # ------------------------------------------------------------------ client
    def _timeout(self) -> httpx.Timeout:
        return httpx.Timeout(
            connect=self.connect_timeout_seconds,
            read=self.timeout_seconds,
            write=self.timeout_seconds,
            pool=self.connect_timeout_seconds,
        )

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self._timeout(),
            transport=self._transport,
        )

    def _policy(self) -> RetryPolicy:
        return RetryPolicy(
            attempts=self.max_attempts, backoff_seconds=self.retry_backoff_seconds
        )

    @staticmethod
    def _retryable(exc: Exception) -> bool:
        return isinstance(
            exc, (httpx.TimeoutException, httpx.TransportError, _TransientStatus)
        )

    async def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> httpx.Response:
        """HTTP request with retry. Maps transport failures to public errors."""

        async def attempt() -> httpx.Response:
            async with self._client() as client:
                response = await client.request(method, path, json=payload)
            if response.status_code >= 500:
                raise _TransientStatus(response.status_code)
            return response

        try:
            return await retry_async(
                attempt, policy=self._policy(), retry_if=self._retryable
            )
        except _TransientStatus as exc:
            raise ProviderUnavailableError(
                "Ollama returned a server error.",
                details={"model": self.model, "status_code": exc.status_code},
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Ollama did not respond in time.",
                details={"model": self.model, "timeout_seconds": self.timeout_seconds},
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "Ollama is not reachable. Start it with `ollama serve`.",
                details={"base_url": self.base_url},
            ) from exc

    # ------------------------------------------------------------------ payload
    def _payload(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float,
        max_tokens: int,
        stop: Sequence[str] | None,
        stream: bool,
        json_mode: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        if stop:
            payload["options"]["stop"] = list(stop)
        if json_mode:
            payload["format"] = "json"
        return payload

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code == 404:
            raise ModelNotFoundError(
                f"Model '{self.model}' is not pulled in Ollama.",
                details={"model": self.model, "hint": f"ollama pull {self.model}"},
            )
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                "Ollama rejected the request.",
                details={
                    "status_code": response.status_code,
                    "body": response.text[:300],
                },
            )

    def _response_from_body(
        self,
        body: dict[str, Any],
        messages: Sequence[ChatMessage],
        *,
        started: float,
    ) -> LLMResponse:
        text = str((body.get("message") or {}).get("content") or "").strip()
        usage = Usage(
            prompt_tokens=int(
                body.get("prompt_eval_count")
                or count_tokens("".join(message.content for message in messages))
            ),
            completion_tokens=int(body.get("eval_count") or count_tokens(text)),
        )
        return LLMResponse(
            text=text,
            model=self.model,
            provider=self.name,
            usage=usage,
            finish_reason=str(body.get("done_reason") or "stop"),
            latency_ms=self._elapsed(started),
            raw={"eval_duration": body.get("eval_duration")},
        )

    # ----------------------------------------------------------------- complete
    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> LLMResponse:
        started = time.perf_counter()
        payload = self._payload(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=stop,
            stream=False,
        )
        response = await self._request("POST", "/api/chat", payload)
        self._raise_for_status(response)
        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderUnavailableError(
                "Ollama returned a response that is not JSON.",
                details={"model": self.model},
            ) from exc
        return self._response_from_body(body, messages, started=started)

    async def complete_json(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> tuple[dict[str, Any] | None, LLMResponse]:
        """Ollama JSON mode. Still validated before use."""
        started = time.perf_counter()
        payload = self._payload(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=None,
            stream=False,
            json_mode=True,
        )
        response = await self._request("POST", "/api/chat", payload)
        self._raise_for_status(response)
        body = response.json()
        result = self._response_from_body(body, messages, started=started)
        return extract_json_object(result.text), result

    # ------------------------------------------------------------------ stream
    async def astream(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> AsyncIterator[str]:
        payload = self._payload(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=stop,
            stream=True,
        )
        try:
            async with (
                self._client() as client,
                client.stream("POST", "/api/chat", json=payload) as response,
            ):
                if response.status_code >= 400:
                    await response.aread()
                    self._raise_for_status(response)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("error"):
                        raise ProviderUnavailableError(
                            "Ollama stopped the stream.",
                            details={"model": self.model},
                        )
                    piece = str((event.get("message") or {}).get("content") or "")
                    if piece:
                        yield piece
                    if event.get("done"):
                        break
        except (ProviderUnavailableError, ModelNotFoundError):
            raise
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Ollama did not respond in time while streaming.",
                details={"model": self.model},
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "Ollama is not reachable. Start it with `ollama serve`.",
                details={"base_url": self.base_url},
            ) from exc

    # ------------------------------------------------------------- discovery
    async def list_models(self) -> list[str]:
        response = await self._request("GET", "/api/tags")
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                "Ollama model list is unavailable.",
                details={"status_code": response.status_code},
            )
        try:
            body = response.json()
        except ValueError:
            return []
        return [
            str(item.get("name") or item.get("model"))
            for item in body.get("models", [])
            if item.get("name") or item.get("model")
        ]

    async def model_available(self) -> bool:
        try:
            models = await self.list_models()
        except (ProviderUnavailableError, ProviderTimeoutError):
            return False
        wanted = self.model.removesuffix(":latest")
        return any(name.removesuffix(":latest") == wanted for name in models)

    async def health(self) -> bool:
        return await self.model_available()

    async def model_details(self) -> dict[str, Any]:
        """Best-effort ``/api/show`` metadata (empty when unsupported)."""
        try:
            response = await self._request("POST", "/api/show", {"model": self.model})
            if response.status_code >= 400:
                return {}
            body = response.json()
        except (ProviderUnavailableError, ProviderTimeoutError, ValueError):
            return {}
        return {
            key: body.get(key)
            for key in ("details", "model_info", "capabilities")
            if key in body
        }

    def capabilities(self) -> dict[str, object]:
        return {
            **super().capabilities(),
            "base_url": self.base_url,
            "connect_timeout_seconds": self.connect_timeout_seconds,
            "request_timeout_seconds": self.timeout_seconds,
            "max_attempts": self.max_attempts,
            "model_discovery": True,
        }

    @staticmethod
    def _elapsed(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 2)


__all__ = ["OllamaLLMProvider"]
