"""Mocked tests for the bounded Ollama chat transport."""

import asyncio
import json
from importlib import import_module

import httpx
import pytest

from ai_film_studio.storyboard.application.provider_ports import GenerationRequest
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import (
    ProviderProtocolError,
    ProviderStateUncertain,
    ProviderTimeout,
    ResponseTooLarge,
)
from ai_film_studio.storyboard.infrastructure.ollama import OllamaDiscovery

SETTINGS = StoryboardSettings()


def request(**changes: object) -> GenerationRequest:
    return GenerationRequest.model_validate(
        {
            "stage_id": "outline",
            "execution_id": "exec-" + "a" * 32,
            "model_name": SETTINGS.model,
            "expected_model_digest": SETTINGS.model_digest,
            "prompt_template_version": "1.0",
            "messages": [{"role": "user", "content": "Outline."}],
            "output_schema": {"type": "object"},
            "options": {
                "num_ctx": 4096,
                "num_predict": 512,
                "temperature": 0.2,
                "seed": 42,
                "keep_alive_seconds": 120,
            },
            "deadline_seconds": 180,
            **changes,
        }
    )


def adapter(handler):
    module = import_module("ai_film_studio.storyboard.infrastructure.ollama_transport")
    return module.OllamaChatTransport(SETTINGS, transport=httpx.MockTransport(handler))


def test_request_maps_only_typed_options() -> None:
    def respond(http_request: httpx.Request) -> httpx.Response:
        assert str(http_request.url) == "http://127.0.0.1:11434/api/chat"
        assert http_request.method == "POST"
        assert http_request.extensions["timeout"] == {
            "connect": 10.0,
            "read": 120.0,
            "write": 30.0,
            "pool": 10.0,
        }
        assert json.loads(http_request.content) == {
            "model": SETTINGS.model,
            "stream": False,
            "messages": [{"role": "user", "content": "Outline."}],
            "format": {"type": "object"},
            "keep_alive": 120,
            "options": {"num_ctx": 4096, "num_predict": 512, "temperature": 0.2, "seed": 42},
        }
        return httpx.Response(200, content=b"{}")

    assert asyncio.run(adapter(respond).chat(request())) == b"{}"


class Chunks(httpx.AsyncByteStream):
    closed = False

    async def __aiter__(self):
        yield b"abc"
        yield b"def"

    async def aclose(self) -> None:
        self.closed = True


def test_actual_bytes_are_bounded_and_stream_is_closed() -> None:
    stream = Chunks()

    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Length": "1"}, stream=stream)

    with pytest.raises(ResponseTooLarge):
        asyncio.run(adapter(respond).chat(request(max_response_bytes=5)))
    assert stream.closed


def test_hard_deadline_cancels_the_request() -> None:
    async def slow(_: httpx.Request) -> httpx.Response:
        await asyncio.Event().wait()
        raise AssertionError("Unreachable.")

    with pytest.raises(ProviderTimeout):
        asyncio.run(adapter(slow).chat(request(deadline_seconds=0.02)))


def test_transport_rejects_unapproved_route_before_http() -> None:
    transport = adapter(lambda _: pytest.fail("Unexpected HTTP call"))
    with pytest.raises(ProviderProtocolError, match="not authorized"):
        asyncio.run(
            transport.exchange("POST", "/api/pull", payload=None, deadline_seconds=1, max_bytes=128)
        )


def test_adapter_marks_interrupted_generation_as_uncertain() -> None:
    async def slow(_: httpx.Request) -> httpx.Response:
        await asyncio.Event().wait()
        raise AssertionError("Unreachable.")

    provider = OllamaDiscovery(SETTINGS, transport=httpx.MockTransport(slow))
    with pytest.raises(ProviderStateUncertain) as failure:
        asyncio.run(provider.generate(request(deadline_seconds=0.02)))
    assert isinstance(failure.value.__cause__, ProviderTimeout)
