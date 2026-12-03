"""Bridge to the existing per-user cooperative resource lock on Windows."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import Identifier, safe_path
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.infrastructure.model_session import ResourceSession
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    archive_shared_json,
    clear_shared_record,
    read_shared_json,
    replace_shared_json,
)


class WindowsResourceState:
    def __init__(self, root: Path, coordinator: ResourceCoordinator) -> None:
        self.root = CandidateStore(root).root
        self.coordinator = coordinator

    @contextmanager
    def project_lock(self) -> Iterator[None]:
        with self.coordinator.project_lock(self.root):
            yield

    @contextmanager
    def shared_lock(self) -> Iterator[None]:
        with self.coordinator.shared_lock():
            yield

    def read(self, name: str) -> object | None:
        return read_shared_json(self.coordinator.state_directory, name)

    def write(self, name: str, value: dict[str, object]) -> None:
        replace_shared_json(self.coordinator.state_directory, name, value)

    def archive_recovery(self, name: str, value: dict[str, object]) -> None:
        archive_shared_json(self.coordinator.state_directory, name, value)

    def clear(self, name: str) -> None:
        clear_shared_record(self.coordinator.state_directory, name)

    def require_ollama_idle(self) -> None:
        if self.read("uncertainty.json") is not None:
            raise ImageProviderError("Unresolved storyboard resource uncertainty.")
        previous = self.read("active-session.json")
        if previous is not None:
            try:
                record = ResourceSession.model_validate(previous)
            except ValidationError as exc:
                raise ImageProviderError("Invalid storyboard resource session.") from exc
            if record.status != "released" or not record.unload_verified:
                raise ImageProviderError("Storyboard resource session requires recovery.")

    def event(self, attempt_id: str, value: dict[str, object]) -> None:
        import os

        TypeAdapter(Identifier).validate_python(attempt_id, strict=True)
        safe_path(attempt_id)
        directory = self.root / ".images" / "attempts" / attempt_id
        CandidateStore._inspect(directory)
        directory.mkdir(parents=True, exist_ok=True)
        CandidateStore._inspect(directory)
        # Immutable event; a partially written event is diagnostic evidence, not acceptance.
        path = directory / f"event-{uuid4().hex}.json"
        data = canonical_json(value)
        with path.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
