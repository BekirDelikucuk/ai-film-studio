"""Composition for the owned Windows image runtime."""

import os
from pathlib import Path

from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.infrastructure.runtime import ManagedRuntime
from ai_film_studio.image_provider.infrastructure.runtime_identity import RuntimePaths
from ai_film_studio.image_provider.infrastructure.windows_backend import WindowsBackend
from ai_film_studio.image_provider.infrastructure.windows_state import WindowsResourceState
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    shared_state_directory,
)


def build_runtime(root: Path, paths: RuntimePaths, settings: ImageSettings) -> ManagedRuntime:
    coordinator = ResourceCoordinator(shared_state_directory(os.environ.get("LOCALAPPDATA")))
    return ManagedRuntime(
        WindowsResourceState(root, coordinator), WindowsBackend(root, paths, settings), settings
    )
