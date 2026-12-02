"""Local Ollama discovery using only a mock HTTP transport."""

import asyncio
import json
from importlib import import_module

import httpx
import pytest
from pydantic import ValidationError

from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import ModelIdentityMismatch, ProviderError

SETTINGS = StoryboardSettings()


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.org",
        "http://localhost:11434",
        "http://user@127.0.0.1:11434",
        "http://127.0.0.1:11434/api",
    ],
)
def test_forbids_other_endpoints(endpoint: str) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.ollama")
    invalid = SETTINGS.model_copy(update={"endpoint": endpoint})
    with pytest.raises(ValidationError):
        module.OllamaDiscovery(invalid, transport=httpx.MockTransport(lambda _: pytest.fail()))


@pytest.mark.parametrize("case", ["valid", "redirect", "missing", "mismatch", "show-missing"])
def test_discovery_verifies_model_and_uses_only_allowlisted_routes(case: str, monkeypatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:80")
    module = import_module("ai_film_studio.storyboard.infrastructure.ollama")
    calls = []
    client_type = httpx.AsyncClient

    def checked_client(**kwargs):
        assert kwargs["trust_env"] is False
        assert kwargs["follow_redirects"] is False
        return client_type(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", checked_client)

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1"
        assert request.url.port == 11434
        calls.append((request.method, request.url.path))
        path = request.url.path
        if path == "/api/version":
            if case == "redirect":
                return httpx.Response(302, headers={"Location": "https://example.invalid/"})
            return httpx.Response(200, json={"version": "0.40.18"})
        if path == "/api/tags":
            entries = (
                []
                if case == "missing"
                else [
                    {
                        "name": SETTINGS.model,
                        "digest": "f" * 64 if case == "mismatch" else SETTINGS.model_digest,
                    }
                ]
            )
            return httpx.Response(200, json={"models": entries})
        if path == "/api/show":
            assert json.loads(request.content) == {"model": SETTINGS.model}
            if case == "show-missing":
                return httpx.Response(404)
            return httpx.Response(200, json={"details": {"quantization_level": "Q4_K_M"}})
        if path == "/api/ps":
            return httpx.Response(
                200, json={"models": [{"name": SETTINGS.model, "digest": SETTINGS.model_digest}]}
            )
        pytest.fail(f"Unexpected request: {request.url}")

    discovery = module.OllamaDiscovery(SETTINGS, transport=httpx.MockTransport(respond))
    if case == "valid":

        async def run() -> None:
            model = await discovery.discover_model(SETTINGS.model, SETTINGS.model_digest)
            assert model.provider_version == "0.40.18"
            assert model.model_digest == SETTINGS.model_digest
            assert model.quantization == "Q4_K_M"
            assert (await discovery.list_loaded_models())[0].model_digest == SETTINGS.model_digest

        asyncio.run(run())
        assert calls == [
            ("GET", "/api/version"),
            ("GET", "/api/tags"),
            ("POST", "/api/show"),
            ("GET", "/api/ps"),
        ]
    else:
        error = ModelIdentityMismatch if case == "mismatch" else ProviderError
        with pytest.raises(error):
            asyncio.run(discovery.discover_model(SETTINGS.model, SETTINGS.model_digest))
        if case == "redirect":
            assert calls == [("GET", "/api/version")]


def test_does_not_query_an_unconfigured_model() -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.ollama")
    discovery = module.OllamaDiscovery(
        SETTINGS, transport=httpx.MockTransport(lambda _: pytest.fail("Unexpected HTTP call"))
    )
    with pytest.raises(ModelIdentityMismatch):
        asyncio.run(discovery.discover_model("different-model", SETTINGS.model_digest))


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(302, headers={"Location": "https://example.invalid/"}),
        httpx.Response(200, content=b"malformed"),
        httpx.Response(200, json={"done": False}),
        httpx.Response(200, json={"done": True, "done_reason": "unload"}),
    ],
)
def test_unload_route_is_strictly_local_and_validated(response: httpx.Response) -> None:
    from ai_film_studio.storyboard.application.provider_ports import ModelIdentity

    module = import_module("ai_film_studio.storyboard.infrastructure.ollama")
    identity = ModelIdentity(
        provider_name="ollama",
        provider_version="1.0",
        model_name=SETTINGS.model,
        model_digest=SETTINGS.model_digest,
    )

    def transport(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/generate"
        assert json.loads(request.content) == {
            "model": SETTINGS.model,
            "keep_alive": 0,
            "stream": False,
        }
        return response

    discovery = module.OllamaDiscovery(SETTINGS, transport=httpx.MockTransport(transport))
    if response.is_success and b'"done":true' in response.content:
        asyncio.run(discovery.unload_model(identity))
    else:
        with pytest.raises(ProviderError):
            asyncio.run(discovery.unload_model(identity))
