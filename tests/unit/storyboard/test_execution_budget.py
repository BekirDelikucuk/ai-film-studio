"""Verify cancellation, execution deadlines and the separate cleanup window."""

import asyncio
from importlib import import_module
from unittest.mock import AsyncMock

import pytest

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationRequest,
    GenerationResponse,
)
from ai_film_studio.storyboard.domain.errors import GenerationCancelled, ProviderTimeout


def budget(**settings):
    module = import_module("ai_film_studio.storyboard.application.execution_budget")
    return module.ExecutionBudget(**settings)


def test_dispatch_uses_shorter_remaining_budget() -> None:
    now = [10.0]
    execution = budget(execution_seconds=20, clock=lambda: now[0])
    now[0] += 17
    assert execution.request_timeout(180) == 3
    assert execution.request_timeout(1) == 1
    now[0] += 3
    with pytest.raises(ProviderTimeout):
        execution.request_timeout(180)


def test_cancellation_prevents_new_dispatch_but_allows_cleanup() -> None:
    execution = budget(cleanup_seconds=3)
    execution.cancel()
    with pytest.raises(GenerationCancelled):
        execution.request_timeout(180)
    assert asyncio.run(execution.cleanup(lambda: asyncio.sleep(0, result="clean"))) == "clean"


def test_cleanup_has_its_own_hard_timeout() -> None:
    execution = budget(cleanup_seconds=0.01)

    async def never_finishes() -> None:
        await asyncio.Event().wait()

    with pytest.raises(ProviderTimeout, match="cleanup"):
        asyncio.run(execution.cleanup(never_finishes))


def test_dispatch_applies_remaining_time_and_stops_after_cancellation() -> None:
    req = GenerationRequest.model_validate(
        {
            "stage_id": "outline",
            "execution_id": "exec-" + "a" * 32,
            "model_name": "model",
            "expected_model_digest": "a" * 64,
            "prompt_template_version": "1.0",
            "messages": [{"role": "user", "content": "Outline"}],
            "output_schema": {"type": "object"},
            "deadline_seconds": 180,
            "options": {
                "num_ctx": 4096,
                "num_predict": 512,
                "temperature": 0.2,
                "seed": 42,
                "keep_alive_seconds": 120,
            },
        }
    )
    response = GenerationResponse(content=b"{}", done_reason="stop")
    provider = AsyncMock()
    provider.generate.return_value = response
    execution = budget(execution_seconds=20, clock=lambda: 10.0)

    assert asyncio.run(execution.dispatch(provider, req)) is response
    sent = provider.generate.await_args.args[0]
    assert sent.deadline_seconds == 20
    execution.cancel()
    with pytest.raises(GenerationCancelled):
        asyncio.run(execution.dispatch(provider, req))
    provider.generate.assert_awaited_once()


@pytest.mark.parametrize(
    "invalid", [{"execution_seconds": 1801}, {"cleanup_seconds": float("nan")}]
)
def test_rejects_invalid_execution_windows(invalid: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        budget(**invalid)


def test_rejects_invalid_request_window() -> None:
    with pytest.raises(ValueError):
        budget().request_timeout(float("inf"))
