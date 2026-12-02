"""Lazy composition for local storyboard commands."""

import os
from collections.abc import Callable
from pathlib import Path

from ai_film_studio.storyboard.application.generation_service import GenerationService
from ai_film_studio.storyboard.application.provider_ports import LanguageModelProvider
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.infrastructure.generation_backend import build_generation_service
from ai_film_studio.storyboard.infrastructure.job_repository import JobRepository
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    shared_state_directory,
)
from ai_film_studio.storyboard.infrastructure.resource_recovery import recover_resources
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
from ai_film_studio.storyboard.infrastructure.revision_editing import RevisionEditor
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository
from ai_film_studio.storyboard.infrastructure.shot_regeneration import ShotRegenerator


def _local_provider(settings: StoryboardSettings) -> LanguageModelProvider:
    from ai_film_studio.storyboard.infrastructure.ollama import OllamaDiscovery

    return OllamaDiscovery(settings)


class StoryboardFactory:
    """Compose read-only, review, and inference operations independently."""

    def __init__(
        self,
        *,
        local_appdata: str | None,
        settings: StoryboardSettings | None = None,
        provider_factory: Callable[[StoryboardSettings], LanguageModelProvider] = _local_provider,
    ) -> None:
        self._local_appdata = local_appdata
        self._settings = StoryboardSettings.model_validate(settings or StoryboardSettings())
        self._provider_factory = provider_factory

    def storage(self, root: Path) -> ProjectStorage:
        return ProjectStorage(root)

    def jobs(self, root: Path) -> JobRepository:
        return JobRepository(self.storage(root))

    def revisions(self, root: Path) -> RevisionRepository:
        return RevisionRepository(self.storage(root))

    def editor(self, root: Path) -> RevisionEditor:
        return RevisionEditor(self.storage(root), ResourceCoordinator(None))

    def approval(self, root: Path) -> RevisionApproval:
        return RevisionApproval(self.storage(root), ResourceCoordinator(None))

    def _shared(self) -> ResourceCoordinator:
        return ResourceCoordinator(shared_state_directory(self._local_appdata))

    def generation(self, root: Path) -> GenerationService:
        storage = self.storage(root)
        coordinator = self._shared()
        return build_generation_service(
            storage,
            coordinator,
            self._provider_factory(self._settings),
            self._settings,
        )

    def regeneration(self, root: Path) -> ShotRegenerator:
        storage = self.storage(root)
        coordinator = self._shared()
        return ShotRegenerator(
            storage,
            coordinator,
            self._provider_factory(self._settings),
            self._settings,
        )

    async def recover(
        self, *, operator_confirmed_restart: bool, operator_confirmed_clients_quiescent: bool
    ) -> dict[str, object]:
        return await recover_resources(
            self._shared(),
            self._provider_factory(self._settings),
            self._settings,
            operator_confirmed_restart=operator_confirmed_restart,
            operator_confirmed_clients_quiescent=operator_confirmed_clients_quiescent,
        )


def build_storyboard_factory() -> StoryboardFactory:
    """Read the documented per-user Windows state location at command execution."""
    return StoryboardFactory(local_appdata=os.environ.get("LOCALAPPDATA"))
