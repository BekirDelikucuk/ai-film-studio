"""Mocked lifecycle tests for durable model ownership."""

import asyncio
from importlib import import_module
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.provider_ports import (
    GenerationRequest,
    GenerationResponse,
    LoadedModel,
    ModelIdentity,
)
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import (
    ModelIdentityMismatch,
    ProviderStateUncertain,
    ResourceBusyError,
)
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    read_shared_json,
    replace_shared_json,
)

SETTINGS = StoryboardSettings()
EXECUTION = "exec-" + "a" * 32
ATTEMPT = "attempt-" + "a" * 32
MODEL = ModelIdentity(
    provider_name="fake",
    provider_version="1.0",
    model_name=SETTINGS.model,
    model_digest=SETTINGS.model_digest,
)
LOADED = LoadedModel(model_name=MODEL.model_name, model_digest=MODEL.model_digest)


def request() -> GenerationRequest:
    return GenerationRequest.model_validate(
        {
            "stage_id": "outline",
            "execution_id": EXECUTION,
            "model_name": MODEL.model_name,
            "expected_model_digest": MODEL.model_digest,
            "prompt_template_version": "1.0",
            "messages": [{"role": "user", "content": "Outline"}],
            "output_schema": {"type": "object"},
            "options": {
                "num_ctx": 4096,
                "num_predict": 512,
                "temperature": 0.2,
                "seed": 42,
                "keep_alive_seconds": 120,
            },
            "deadline_seconds": 60,
        }
    )


def provider():
    fake = AsyncMock()
    fake.discover_model.return_value = MODEL
    fake.list_loaded_models.return_value = ()
    fake.generate.return_value = GenerationResponse(content=b"{}", done_reason="stop")
    return fake


def open_session(state: Path, fake):
    module = import_module("ai_film_studio.storyboard.infrastructure.model_session")
    return module.open_model_session(
        ResourceCoordinator(state),
        fake,
        SETTINGS,
        ExecutionBudget(),
        execution_id=EXECUTION,
    )


def test_unresolved_image_resources_block_ollama_before_provider_access(tmp_path: Path) -> None:
    fake = provider()
    replace_shared_json(tmp_path, "image-uncertainty.json", {"reason": "lost dispatch"})

    async def run() -> None:
        with pytest.raises(ProviderStateUncertain, match="image resource session"):
            async with open_session(tmp_path, fake):
                pytest.fail("Ollama admitted with unresolved image resources.")

    asyncio.run(run())
    assert not fake.mock_calls


def test_records_flight_before_dispatch_and_verifies_unload(tmp_path: Path) -> None:
    fake = provider()
    fake.list_loaded_models.side_effect = [(), (LOADED,), ()]

    async def generate(_request: GenerationRequest) -> GenerationResponse:
        entry = read_shared_json(tmp_path, "active-session.json")
        assert isinstance(entry, dict)
        assert entry["status"] == "request_in_flight"
        assert entry["active_attempt_id"] == ATTEMPT
        return GenerationResponse(content=b"{}", done_reason="stop")

    fake.generate.side_effect = generate

    async def run() -> None:
        async with open_session(tmp_path, fake) as session:
            assert (await session.dispatch(request(), attempt_id=ATTEMPT)).content == b"{}"

    asyncio.run(run())
    fake.unload_model.assert_awaited_once_with(MODEL)
    entry = read_shared_json(tmp_path, "active-session.json")
    assert isinstance(entry, dict) and entry["status"] == "released" and entry["unload_verified"]


def test_uncertain_dispatch_blocks_new_inference_and_does_not_unload(tmp_path: Path) -> None:
    fake = provider()
    fake.generate.side_effect = ProviderStateUncertain("Connection lost.")

    async def run() -> None:
        with pytest.raises(ProviderStateUncertain):
            async with open_session(tmp_path, fake) as session:
                await session.dispatch(request(), attempt_id=ATTEMPT)
        with pytest.raises(ProviderStateUncertain):
            async with open_session(tmp_path, fake):
                pytest.fail("Unresolved session was accepted.")

    asyncio.run(run())
    fake.unload_model.assert_not_awaited()
    assert read_shared_json(tmp_path, "uncertainty.json") is not None


def test_reject_preexisting_residency_without_unloading(tmp_path: Path) -> None:
    fake = provider()
    fake.list_loaded_models.return_value = (LOADED,)

    async def run() -> None:
        with pytest.raises(ResourceBusyError):
            async with open_session(tmp_path, fake):
                pytest.fail("Externally loaded model was accepted.")

    asyncio.run(run())
    fake.unload_model.assert_not_awaited()


def test_abandoned_session_blocks_even_when_provider_is_empty(tmp_path: Path) -> None:
    replace_shared_json(tmp_path, "active-session.json", {"status": "request_in_flight"})
    fake = provider()

    async def run() -> None:
        with pytest.raises(ProviderStateUncertain):
            async with open_session(tmp_path, fake):
                pytest.fail("Abandoned session was accepted.")

    asyncio.run(run())
    fake.list_loaded_models.assert_not_awaited()


def test_loaded_model_remaining_after_unload_marks_uncertainty(tmp_path: Path) -> None:
    fake = provider()
    fake.list_loaded_models.side_effect = [(), (LOADED,), (LOADED,)]

    async def run() -> None:
        with pytest.raises(ProviderStateUncertain):
            async with open_session(tmp_path, fake) as session:
                await session.dispatch(request(), attempt_id=ATTEMPT)

    asyncio.run(run())
    assert read_shared_json(tmp_path, "uncertainty.json") is not None


def test_active_cancellation_records_uncertainty_and_does_not_unload(tmp_path: Path) -> None:
    fake = provider()

    async def run() -> None:
        started = asyncio.Event()

        async def generate(_request: GenerationRequest) -> GenerationResponse:
            started.set()
            await asyncio.Event().wait()
            raise AssertionError("Unreachable.")

        fake.generate.side_effect = generate
        async with open_session(tmp_path, fake) as session:
            task = asyncio.create_task(session.dispatch(request(), attempt_id=ATTEMPT))
            await started.wait()
            with pytest.raises(ResourceBusyError):
                await session.dispatch(request(), attempt_id=ATTEMPT)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())
    fake.generate.assert_awaited_once()
    fake.unload_model.assert_not_awaited()
    assert read_shared_json(tmp_path, "uncertainty.json") is not None


def test_unrelated_residency_after_request_is_not_unloaded(tmp_path: Path) -> None:
    fake = provider()
    external = LoadedModel(model_name="other", model_digest="f" * 64)
    fake.list_loaded_models.side_effect = [(), (external,)]

    async def run() -> None:
        with pytest.raises(ProviderStateUncertain):
            async with open_session(tmp_path, fake) as session:
                await session.dispatch(request(), attempt_id=ATTEMPT)

    asyncio.run(run())
    fake.unload_model.assert_not_awaited()
    assert read_shared_json(tmp_path, "uncertainty.json") is not None


def test_wrong_request_identity_never_dispatches(tmp_path: Path) -> None:
    fake = provider()

    async def run() -> None:
        async with open_session(tmp_path, fake) as session:
            wrong = request().model_copy(update={"expected_model_digest": "f" * 64})
            with pytest.raises(ModelIdentityMismatch):
                await session.dispatch(wrong, attempt_id=ATTEMPT)

    asyncio.run(run())
    fake.generate.assert_not_awaited()


def test_discovered_digest_must_match_before_residency_check(tmp_path: Path) -> None:
    fake = provider()
    fake.discover_model.return_value = MODEL.model_copy(update={"model_digest": "f" * 64})

    async def run() -> None:
        with pytest.raises(ModelIdentityMismatch, match="Discovered model"):
            async with open_session(tmp_path, fake):
                pytest.fail("A mismatched model was accepted.")

    asyncio.run(run())
    fake.list_loaded_models.assert_not_awaited()
    assert read_shared_json(tmp_path, "active-session.json") is None


def test_released_session_cannot_dispatch_again(tmp_path: Path) -> None:
    fake = provider()

    async def run() -> None:
        async with open_session(tmp_path, fake) as session:
            await session.close()
            with pytest.raises(ProviderStateUncertain, match="cannot dispatch"):
                await session.dispatch(request(), attempt_id=ATTEMPT)

    asyncio.run(run())
    fake.generate.assert_not_awaited()
    assert read_shared_json(tmp_path, "uncertainty.json") is None


def test_well_formed_abandoned_session_blocks_new_ownership(tmp_path: Path) -> None:
    fake = provider()

    async def run() -> None:
        async with open_session(tmp_path, fake):
            active = read_shared_json(tmp_path, "active-session.json")
        assert isinstance(active, dict)
        replace_shared_json(tmp_path, "active-session.json", active)
        fake.reset_mock()
        with pytest.raises(ProviderStateUncertain, match="requires explicit recovery"):
            async with open_session(tmp_path, fake):
                pytest.fail("An abandoned session was accepted.")

    asyncio.run(run())
    fake.discover_model.assert_not_awaited()


@pytest.mark.parametrize(
    "change",
    [
        {"unload_verified": True},
        {"status": "request_in_flight"},
        {"active_attempt_id": ATTEMPT},
        {"status": "uncertain"},
        {"uncertainty_reason": "Unexpected on an active session."},
    ],
)
def test_persisted_session_state_rejects_conflicting_evidence(change: dict[str, object]) -> None:
    from pydantic import ValidationError

    from ai_film_studio.storyboard.infrastructure.model_session import ResourceSession

    data = {
        "schema_version": "1.0",
        "session_id": "session-" + "a" * 32,
        "execution_id": EXECUTION,
        "provider_endpoint": SETTINGS.endpoint,
        "provider_version": MODEL.provider_version,
        "model_name": MODEL.model_name,
        "model_digest": MODEL.model_digest,
        "owner_process_id": 1,
        "status": "active",
        "active_attempt_id": None,
        "created_at": "2026-12-02T12:00:00Z",
        "updated_at": "2026-12-02T12:00:00Z",
        "uncertainty_reason": None,
        "unload_verified": False,
    }
    assert ResourceSession.model_validate(data).status == "active"
    with pytest.raises(ValidationError):
        ResourceSession.model_validate({**data, **change})
