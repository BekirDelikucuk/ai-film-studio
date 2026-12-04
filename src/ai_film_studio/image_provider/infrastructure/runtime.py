"""Single owned-session lifecycle; operating-system actions are explicit ports."""

import os
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Protocol
from uuid import uuid4

from ai_film_studio.image_provider.application.service import OwnedSession
from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import GenerationNotStarted, ImageProviderError
from ai_film_studio.image_provider.domain.models import ImageRequest
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.image_provider.infrastructure.resources import (
    IMAGE_ACTIVE,
    IMAGE_UNCERTAINTY,
    ImageResourceSession,
    recover_image_resources,
    require_image_idle,
)
from ai_film_studio.storyboard.domain.errors import StoryboardError


class ResourceState(Protocol):
    def project_lock(self) -> AbstractContextManager[None]: ...

    def shared_lock(self) -> AbstractContextManager[None]: ...

    def read(self, name: str) -> object | None: ...

    def write(self, name: str, value: dict[str, object]) -> None: ...

    def require_ollama_idle(self) -> None: ...

    def event(self, attempt_id: str, value: dict[str, object]) -> None: ...

    def archive_recovery(self, name: str, value: dict[str, object]) -> None: ...

    def clear(self, name: str) -> None: ...


class RuntimeBackend(Protocol):
    def verify_batch(self, profile: ModelProfile) -> AbstractContextManager[None]: ...

    def preflight(self, profile: ModelProfile) -> None: ...

    def open(
        self,
        attempt_id: str,
        request: ImageRequest,
        profile: ModelProfile,
    ) -> AbstractContextManager[OwnedSession]: ...

    def cleanup_evidence(self) -> dict[str, object]: ...

    def verify_recovery_idle(self, session: ImageResourceSession) -> None: ...


class ManagedRuntime:
    """Serialize project/shared ownership and persist uncertainty before releasing locks.

    A backend must own only a freshly started process and provide verified cleanup.
    No automatic recovery or repeat dispatch is provided by this class.
    """

    def __init__(
        self, state: ResourceState, backend: RuntimeBackend, settings: ImageSettings
    ) -> None:
        self.state = state
        self.backend = backend
        self.settings = settings
        self._provenance: dict[str, object] = {}
        self.last_session: ImageResourceSession | None = None
        self._project_locked = False

    @contextmanager
    def project_operation(self) -> Iterator[None]:
        if self._project_locked:
            raise ImageProviderError("Nested image project operation is not supported.")
        with self.state.project_lock():
            self._project_locked = True
            self.last_session = None
            try:
                yield
            finally:
                self._project_locked = False

    @contextmanager
    def operation(
        self,
        attempt_id: str,
        request: ImageRequest,
        profile: ModelProfile,
    ) -> Iterator[OwnedSession]:
        if not self._project_locked:
            raise ImageProviderError("Project lock is required before shared admission.")
        self._provenance = {}
        with self.state.shared_lock():
            try:
                require_image_idle(self.state.read)
                self.state.require_ollama_idle()
                self.backend.preflight(profile)
            except (ImageProviderError, StoryboardError) as exc:
                raise GenerationNotStarted(str(exc)) from exc
            record = ImageResourceSession(
                session_id=f"session-{uuid4().hex}",
                attempt_id=attempt_id,
                request_sha256=request.identity(),
                owner_pid=os.getpid(),
                port=self.settings.port,
                status="starting",
            )

            def transition(status: str, *, released: bool = False) -> None:
                nonlocal record
                record = ImageResourceSession.model_validate(
                    {
                        **record.model_dump(),
                        "status": status,
                        "cleanup_verified": released,
                    }
                )
                payload = record.model_dump(mode="json")
                self.last_session = record
                self.state.write(IMAGE_ACTIVE, payload)
                self.state.event(attempt_id, payload)

            # Write the intent before any operation that might start a provider.
            transition("starting")
            try:
                with self.backend.open(attempt_id, request, profile) as session:
                    transition("active")
                    # Conservative: a crash at any point after this record is uncertain.
                    transition("request_in_flight")
                    yield session
                    transition("cleaning_up")
                evidence = self.backend.cleanup_evidence()
                if evidence.get("cleanup_verified") is not True:
                    raise ImageProviderError("Owned process cleanup was not verified.")
                transition("released", released=True)
                self._provenance = {**evidence, "session": record.model_dump(mode="json")}
            except BaseException:
                # A failed journal update must not clear the already-durable active record.
                self.state.write(
                    IMAGE_UNCERTAINTY,
                    {
                        "schema_version": "1.0",
                        "attempt_id": attempt_id,
                        "session_id": record.session_id,
                        "reason": "Session completion not verified.",
                    },
                )
                transition("uncertain")
                raise

    def provenance(self) -> dict[str, object]:
        return dict(self._provenance)

    def batch_operation(self, profile: ModelProfile) -> AbstractContextManager[None]:
        if not self._project_locked:
            raise ImageProviderError("Project lock is required before batch verification.")
        return self.backend.verify_batch(profile)

    def recover(self, *, confirmed: bool) -> None:
        with self.project_operation(), self.state.shared_lock():
            self.state.require_ollama_idle()
            recover_image_resources(
                self.state, self.backend.verify_recovery_idle, confirmed=confirmed
            )
