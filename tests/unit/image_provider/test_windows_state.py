import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows cooperative lock")


def test_image_guard_blocks_ollama_before_discovery(tmp_path: Path) -> None:
    import asyncio
    from unittest.mock import AsyncMock

    from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
    from ai_film_studio.storyboard.config import StoryboardSettings
    from ai_film_studio.storyboard.domain.errors import ProviderStateUncertain
    from ai_film_studio.storyboard.infrastructure.model_session import open_model_session
    from ai_film_studio.storyboard.infrastructure.resource_coordination import (
        ResourceCoordinator,
        replace_shared_json,
    )

    fake = AsyncMock()
    coordinator = ResourceCoordinator(tmp_path)
    with coordinator.shared_lock():
        replace_shared_json(tmp_path, "image-uncertainty.json", {"reason": "test"})

    async def run() -> None:
        with pytest.raises(ProviderStateUncertain):
            async with open_model_session(
                coordinator,
                fake,
                StoryboardSettings(),
                ExecutionBudget(),
                execution_id="exec-" + "a" * 32,
            ):
                pytest.fail("Unexpected Ollama admission")

    asyncio.run(run())
    fake.discover_model.assert_not_awaited()


def test_abandoned_ollama_blocks_image_state(tmp_path: Path) -> None:
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.image_provider.infrastructure.windows_state import WindowsResourceState
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    root = tmp_path / "project"
    root.mkdir()
    state = WindowsResourceState(root, ResourceCoordinator(tmp_path / "shared"))
    with state.project_lock(), state.shared_lock():
        state.require_ollama_idle()
        state.write("active-session.json", {"status": "active"})
        with pytest.raises(ImageProviderError):
            state.require_ollama_idle()
