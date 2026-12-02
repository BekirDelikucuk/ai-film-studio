"""Provider-neutral contracts exercised with a fake asynchronous implementation."""

import asyncio

import pytest
from pydantic import ValidationError

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationOptions,
    GenerationRequest,
    GenerationResponse,
    LanguageModelProvider,
    LoadedModel,
    ModelIdentity,
)


def options(**changes: object) -> GenerationOptions:
    return GenerationOptions.model_validate(
        {
            "num_ctx": 4096,
            "temperature": 0.2,
            "num_predict": 512,
            "seed": 42,
            "keep_alive_seconds": 120,
            **changes,
        }
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"num_ctx": 4096.0},
        {"seed": True},
        {"num_predict": 1025},
        {"temperature": float("nan")},
        {"keep_alive_seconds": 121},
        {"extra": 0},
    ],
)
def test_options_are_strict(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        options(**changes)


def request(**changes: object) -> GenerationRequest:
    return GenerationRequest.model_validate(
        {
            "stage_id": "outline",
            "execution_id": "exec-" + "a" * 32,
            "model_name": "local-model",
            "expected_model_digest": "a" * 64,
            "prompt_template_version": "1.0",
            "messages": [
                {"role": "system", "content": "Write."},
                {"role": "user", "content": "Propose an outline."},
            ],
            "output_schema": {"type": "object", "additionalProperties": False},
            "options": options(),
            "deadline_seconds": 180,
            **changes,
        }
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"max_response_bytes": 1048577},
        {"max_output_bytes": 32769},
        {"deadline_seconds": 181},
        {"messages": []},
        {"messages": [{"role": "tool", "content": "Run me"}]},
        {"output_schema": {"minimum": float("inf")}},
    ],
)
def test_request_admits_only_bounded_inputs(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        request(**changes)


def test_fake_provider_exercises_the_port() -> None:
    class FakeProvider:
        async def discover_model(self, model_name: str, expected_digest: str) -> ModelIdentity:
            return ModelIdentity(
                provider_name="fake",
                provider_version="1",
                model_name=model_name,
                model_digest=expected_digest,
                quantization="Q4_K_M",
            )

        async def list_loaded_models(self) -> tuple[LoadedModel, ...]:
            return ()

        async def unload_model(self, model: ModelIdentity) -> None:
            return None

        async def generate(self, request: GenerationRequest) -> GenerationResponse:
            return GenerationResponse(content=b"{}", done_reason="stop")

    async def run() -> None:
        provider: LanguageModelProvider = FakeProvider()
        job = request()
        model = await provider.discover_model(job.model_name, job.expected_model_digest)
        assert not await provider.list_loaded_models()
        response = await provider.generate(job)
        assert response.content == b"{}"
        await provider.unload_model(model)
        assert model.model_digest == job.expected_model_digest

    asyncio.run(run())
