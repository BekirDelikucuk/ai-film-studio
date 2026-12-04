"""Resource policy and durable ownership guard, independent of telemetry collection."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import Field, ValidationError

from ai_film_studio.image_provider.config import DISK_MIN_BYTES, ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import Digest, Identifier, ImageDocument

IMAGE_ACTIVE = "image-active-session.json"
IMAGE_UNCERTAINTY = "image-uncertainty.json"


class ResourceSample(ImageDocument):
    ram_mib: int = Field(ge=0)
    commit_bytes: int = Field(ge=0)
    gpu_free_mib: int = Field(ge=0)
    gpu_temperature_c: int = Field(ge=0, le=150)
    disk_free_bytes: int = Field(ge=0)

    def admit(self, settings: ImageSettings) -> None:
        if (
            self.ram_mib < settings.min_ram_mib
            or self.commit_bytes < settings.min_commit_bytes
            or self.gpu_free_mib < settings.min_gpu_free_mib
            or self.disk_free_bytes < DISK_MIN_BYTES
        ):
            raise ImageProviderError("Insufficient resources for image generation.")
        self.monitor(settings)

    def monitor(self, settings: ImageSettings) -> None:
        if (
            self.gpu_temperature_c >= settings.max_temperature_c
            or self.commit_bytes < settings.min_running_commit_bytes
        ):
            raise ImageProviderError("Image generation exceeded the resource stop boundary.")


class ImageResourceSession(ImageDocument):
    schema_version: Literal["1.0"] = "1.0"
    session_id: Identifier
    attempt_id: Identifier
    request_sha256: Digest
    owner_pid: int = Field(gt=0)
    port: int = Field(ge=1, le=65535)
    status: Literal[
        "starting", "active", "request_in_flight", "cleaning_up", "released", "uncertain"
    ]
    cleanup_verified: bool = False


def require_image_idle(read: Callable[[str], object | None]) -> None:
    """Caller holds the shared lock. Unknown/malformed state is never treated as idle."""
    if read(IMAGE_UNCERTAINTY) is not None:
        raise ImageProviderError("Unresolved image resource uncertainty.")
    previous = read(IMAGE_ACTIVE)
    if previous is None:
        return
    try:
        session = ImageResourceSession.model_validate(previous)
    except ValidationError as exc:
        raise ImageProviderError("Invalid image resource session.") from exc
    if session.status != "released" or not session.cleanup_verified:
        raise ImageProviderError("Image resource session requires explicit recovery.")


class RecoveryState(Protocol):
    def read(self, name: str) -> object | None: ...

    def write(self, name: str, value: dict[str, object]) -> None: ...

    def archive_recovery(self, name: str, value: dict[str, object]) -> None: ...

    def clear(self, name: str) -> None: ...


def recover_image_resources(
    state: RecoveryState,
    verify_idle: Callable[[ImageResourceSession], None],
    *,
    confirmed: bool,
) -> None:
    """Archive prior evidence under the shared lock before releasing admission."""
    if confirmed is not True:
        raise ImageProviderError("Explicit provider restart confirmation is required.")
    active = state.read(IMAGE_ACTIVE)
    uncertainty = state.read(IMAGE_UNCERTAINTY)
    if active is None and uncertainty is None:
        return
    try:
        session = ImageResourceSession.model_validate(active)
    except ValidationError as exc:
        raise ImageProviderError("Cannot establish prior image resource ownership.") from exc
    if uncertainty is None and session.status == "released" and session.cleanup_verified:
        return
    if uncertainty is not None and (
        not isinstance(uncertainty, dict)
        or uncertainty.get("attempt_id") != session.attempt_id
        or uncertainty.get("session_id") != session.session_id
    ):
        raise ImageProviderError("Conflicting image resource recovery evidence.")
    verify_idle(session)
    state.archive_recovery(
        f"image-recovery-{uuid4().hex}.json",
        {
            "schema_version": "1.0",
            "confirmed_at": datetime.now(UTC).isoformat(),
            "provider_restart_confirmed": True,
            "previous": {IMAGE_ACTIVE: active, IMAGE_UNCERTAINTY: uncertainty},
        },
    )
    state.write(
        IMAGE_ACTIVE,
        {**session.model_dump(mode="json"), "status": "released", "cleanup_verified": True},
    )
    if uncertainty is not None:
        state.clear(IMAGE_UNCERTAINTY)
