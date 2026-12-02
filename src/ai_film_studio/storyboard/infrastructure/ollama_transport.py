"""Bounded asynchronous HTTP exchange for the configured local Ollama service."""

import asyncio
from typing import Literal

import httpx

from ai_film_studio.storyboard.application.provider_ports import GenerationRequest
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import (
    ModelIdentityMismatch,
    ProviderProtocolError,
    ProviderTimeout,
    ProviderUnavailable,
    ResponseTooLarge,
)

OllamaRoute = Literal[
    "/api/version", "/api/tags", "/api/show", "/api/ps", "/api/chat", "/api/generate"
]


class OllamaChatTransport:
    """Send fixed local API requests with phase timeouts and a monotonic deadline."""

    def __init__(
        self, settings: StoryboardSettings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = StoryboardSettings.model_validate(settings)
        self._transport = transport

    async def chat(self, request: GenerationRequest) -> bytes:
        """Send one non-streaming chat request and return its bounded raw envelope."""
        request = GenerationRequest.model_validate(request)
        if (
            request.model_name != self._settings.model
            or request.expected_model_digest != self._settings.model_digest
        ):
            raise ModelIdentityMismatch("Requested model identity does not match configuration.")
        options = request.options.model_dump(exclude={"keep_alive_seconds"})
        payload = {
            "model": request.model_name,
            "stream": False,
            "messages": [message.model_dump() for message in request.messages],
            "format": request.output_schema,
            "keep_alive": request.options.keep_alive_seconds,
            "options": options,
        }
        status, content = await self.exchange(
            "POST",
            "/api/chat",
            payload=payload,
            deadline_seconds=min(request.deadline_seconds, self._settings.request_deadline_seconds),
            max_bytes=request.max_response_bytes,
        )
        if status != 200:
            raise ProviderProtocolError(f"Ollama chat returned unexpected HTTP status {status}.")
        return content

    async def exchange(
        self,
        method: Literal["GET", "POST"],
        route: OllamaRoute,
        *,
        payload: dict[str, object] | None,
        deadline_seconds: float,
        max_bytes: int,
    ) -> tuple[int, bytes]:
        if (method, route) not in {
            ("GET", "/api/version"),
            ("GET", "/api/tags"),
            ("GET", "/api/ps"),
            ("POST", "/api/show"),
            ("POST", "/api/chat"),
            ("POST", "/api/generate"),
        }:
            raise ProviderProtocolError("Ollama API method or route is not authorized.")
        settings = self._settings
        if route == "/api/generate" and payload != {
            "model": settings.model,
            "keep_alive": 0,
            "stream": False,
        }:
            raise ProviderProtocolError("Ollama generate route is restricted to controlled unload.")
        phase_timeout = httpx.Timeout(
            connect=settings.connect_timeout_seconds,
            read=settings.read_timeout_seconds,
            write=settings.write_timeout_seconds,
            pool=settings.pool_timeout_seconds,
        )
        try:
            async with (
                asyncio.timeout(deadline_seconds),
                httpx.AsyncClient(
                    base_url=settings.endpoint,
                    timeout=phase_timeout,
                    trust_env=False,
                    follow_redirects=False,
                    transport=self._transport,
                    headers={"Accept-Encoding": "identity"},
                ) as client,
                client.stream(method, route, json=payload) as response,
            ):
                if response.status_code != 200:
                    return response.status_code, b""
                if (
                    response.headers.get("Content-Encoding", "identity").strip().lower()
                    != "identity"
                ):
                    raise ProviderProtocolError("Ollama returned an unsupported content encoding.")
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(chunk) + len(content) > max_bytes:
                        raise ResponseTooLarge("Ollama response exceeds its byte limit.")
                    content.extend(chunk)
                return response.status_code, bytes(content)
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise ProviderTimeout("Ollama request exceeded its time budget.") from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailable("Could not complete the request to local Ollama.") from exc
