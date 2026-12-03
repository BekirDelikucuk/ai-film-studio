"""Durable lifecycle for exclusive local model sessions."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Self
from uuid import uuid4

from pydantic import Field, StringConstraints, ValidationError, model_validator

from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.provider_ports import (
    ExecutionId,
    GenerationRequest,
    GenerationResponse,
    LanguageModelProvider,
    ModelIdentity,
    ModelName,
    ShortLabel,
)
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.creative_storyboard import UtcTimestamp
from ai_film_studio.storyboard.domain.errors import (
    CompletedResponseProtocolError,
    CompletedResponseTooLarge,
    IncompleteGeneration,
    InvalidStructuredOutput,
    ModelIdentityMismatch,
    ProviderStateUncertain,
    ResourceBusyError,
)
from ai_film_studio.storyboard.domain.validation import Sha256, StoryboardDocument
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    read_shared_json,
    replace_shared_json,
)

ACTIVE_SESSION = "active-session.json"
UNCERTAINTY = "uncertainty.json"
AttemptId = Annotated[
    str, StringConstraints(pattern=r"^attempt-[a-f0-9]{32}$", min_length=40, max_length=40)
]
SessionId = Annotated[
    str, StringConstraints(pattern=r"^session-[a-f0-9]{32}$", min_length=40, max_length=40)
]
SessionStatus = Literal["active", "request_in_flight", "cleaning_up", "released", "uncertain"]


class ResourceSession(StoryboardDocument):
    """The durable state of one local model session."""

    schema_version: Literal["1.0"]
    session_id: SessionId
    execution_id: ExecutionId
    provider_endpoint: Literal["http://127.0.0.1:11434"]
    provider_version: ShortLabel
    model_name: ModelName
    model_digest: Sha256
    owner_process_id: int = Field(ge=1, le=4_294_967_295)
    status: SessionStatus
    active_attempt_id: AttemptId | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    uncertainty_reason: str | None = Field(max_length=2048)
    unload_verified: bool

    @model_validator(mode="after")
    def validate_state(self) -> Self:
        if self.unload_verified != (self.status == "released"):
            raise ValueError("Verified unload is required and allowed only for a released session.")
        if self.status == "request_in_flight" and self.active_attempt_id is None:
            raise ValueError("An in-flight request requires an attempt identity.")
        if self.status not in {"request_in_flight", "uncertain"} and self.active_attempt_id:
            raise ValueError("An inactive request cannot carry an attempt identity.")
        if self.status == "uncertain":
            if not self.uncertainty_reason or not self.uncertainty_reason.strip():
                raise ValueError("An uncertain session requires a diagnostic.")
        elif self.uncertainty_reason is not None:
            raise ValueError("An uncertainty diagnostic requires an uncertain session.")
        return self


class ModelSession:
    """Serialize owned requests and record transitions before provider operations."""

    def __init__(
        self,
        state: Path,
        provider: LanguageModelProvider,
        model: ModelIdentity,
        budget: ExecutionBudget,
        session: ResourceSession,
    ) -> None:
        self._state = state
        self._provider = provider
        self._model = model
        self._budget = budget
        self._session = session

    @property
    def identity(self) -> ModelIdentity:
        return self._model

    def _transition(self, status: SessionStatus, **changes: object) -> None:
        if self._session.status == "uncertain":
            raise ProviderStateUncertain("The session is already marked uncertain.")
        candidate = ResourceSession.model_validate(
            {
                **self._session.model_dump(),
                "status": status,
                "updated_at": datetime.now(UTC),
                **changes,
            }
        )
        replace_shared_json(self._state, ACTIVE_SESSION, candidate.model_dump(mode="json"))
        self._session = candidate

    def _mark_uncertain(self, reason: str) -> None:
        if self._session.status == "uncertain":
            return
        replace_shared_json(
            self._state,
            UNCERTAINTY,
            {
                "execution_id": self._session.execution_id,
                "session_id": self._session.session_id,
                "provider_endpoint": self._session.provider_endpoint,
                "provider_version": self._session.provider_version,
                "model_digest": self._session.model_digest,
                "reason": reason,
                "created_at": datetime.now(UTC).isoformat(),
            },
        )
        self._transition("uncertain", uncertainty_reason=reason, unload_verified=False)

    async def dispatch(self, request: GenerationRequest, *, attempt_id: str) -> GenerationResponse:
        """Persist an in-flight request before invoking the provider."""
        if self._session.status == "request_in_flight":
            raise ResourceBusyError("A request is already in flight in this session.")
        if self._session.status != "active":
            raise ProviderStateUncertain("The model session cannot dispatch requests.")
        if (
            request.execution_id != self._session.execution_id
            or request.model_name != self._model.model_name
            or request.expected_model_digest != self._model.model_digest
        ):
            raise ModelIdentityMismatch("Request does not match the owned execution and model.")
        self._budget.request_timeout(request.deadline_seconds)
        self._transition("request_in_flight", active_attempt_id=attempt_id)
        try:
            response = await self._budget.dispatch(self._provider, request)
        except (
            CompletedResponseProtocolError,
            CompletedResponseTooLarge,
            IncompleteGeneration,
            InvalidStructuredOutput,
        ):
            self._transition("active", active_attempt_id=None)
            raise
        except BaseException:
            self._mark_uncertain("Request ended without sufficient terminal evidence.")
            raise
        self._transition("active", active_attempt_id=None)
        return response

    async def close(self) -> None:
        """Release known owned residency and persist verified completion."""
        if self._session.status in {"released", "uncertain"}:
            return
        if self._session.status != "active":
            self._mark_uncertain("The session closed with a request or cleanup in progress.")
            raise ProviderStateUncertain("The active model session could not safely close.")
        try:
            self._transition("cleaning_up")
            await self._budget.cleanup(self._verify_unload)
            self._transition("released", unload_verified=True)
        except BaseException as exc:
            self._mark_uncertain("Owned residency cleanup could not be verified.")
            if not isinstance(exc, Exception):
                raise
            raise ProviderStateUncertain("Owned residency cleanup could not be verified.") from exc

    async def _verify_unload(self) -> None:
        loaded = await self._provider.list_loaded_models()
        if any(
            model.model_name != self._model.model_name
            or model.model_digest != self._model.model_digest
            for model in loaded
        ):
            raise ProviderStateUncertain("An unrelated model is resident. No unload was sent.")
        if loaded:
            await self._provider.unload_model(self._model)
        if await self._provider.list_loaded_models():
            raise ProviderStateUncertain("The provider still reports loaded models.")


@asynccontextmanager
async def open_model_session(
    coordinator: ResourceCoordinator,
    provider: LanguageModelProvider,
    settings: StoryboardSettings,
    budget: ExecutionBudget,
    *,
    execution_id: str,
    project_root: Path | None = None,
) -> AsyncIterator[ModelSession]:
    """Acquire ownership, reject abandoned sessions and verify model identity."""
    lock = (
        coordinator.shared_lock()
        if project_root is None
        else coordinator.project_and_shared(project_root)
    )
    with lock:
        state = coordinator.state_directory
        # The image provider uses the same cooperative lock and durable ownership boundary.
        from ai_film_studio.image_provider.domain.errors import ImageProviderError
        from ai_film_studio.image_provider.infrastructure.resources import require_image_idle

        try:
            require_image_idle(lambda name: read_shared_json(state, name))
        except ImageProviderError as exc:
            raise ProviderStateUncertain(
                "Unresolved image resource session blocks inference."
            ) from exc
        if read_shared_json(state, UNCERTAINTY) is not None:
            raise ProviderStateUncertain("An unresolved uncertainty record blocks inference.")
        previous = read_shared_json(state, ACTIVE_SESSION)
        if previous is not None:
            try:
                record = ResourceSession.model_validate(previous)
            except ValidationError as exc:
                raise ProviderStateUncertain(
                    "The previous model session record is invalid."
                ) from exc
            if record.status != "released" or not record.unload_verified:
                raise ProviderStateUncertain(
                    "An abandoned model session requires explicit recovery."
                )

        settings = StoryboardSettings.model_validate(settings)
        model = await provider.discover_model(settings.model, settings.model_digest)
        if model.model_name != settings.model or model.model_digest != settings.model_digest:
            raise ModelIdentityMismatch("Discovered model does not match the configured identity.")
        if await provider.list_loaded_models():
            raise ResourceBusyError("Local provider already has loaded models. No unload was sent.")
        now = datetime.now(UTC)
        record = ResourceSession(
            schema_version="1.0",
            session_id=f"session-{uuid4().hex}",
            execution_id=execution_id,
            provider_endpoint=settings.endpoint,
            provider_version=model.provider_version,
            model_name=model.model_name,
            model_digest=model.model_digest,
            owner_process_id=os.getpid(),
            status="active",
            active_attempt_id=None,
            created_at=now,
            updated_at=now,
            uncertainty_reason=None,
            unload_verified=False,
        )
        replace_shared_json(state, ACTIVE_SESSION, record.model_dump(mode="json"))
        session = ModelSession(state, provider, model, budget, record)
        try:
            yield session
        finally:
            await session.close()
