import pytest

from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.resources import ResourceSample


def sample(**changes: int) -> ResourceSample:
    values = dict(
        ram_mib=8192,
        commit_bytes=12 * 1024**3,
        gpu_free_mib=3400,
        gpu_temperature_c=87,
        disk_free_bytes=3 * 1024**3,
    )
    values.update(changes)
    return ResourceSample(**values)


def test_admission_boundaries():
    sample().admit(ImageSettings())


@pytest.mark.parametrize(
    "changes",
    [
        dict(ram_mib=8191),
        dict(commit_bytes=12 * 1024**3 - 1),
        dict(gpu_free_mib=3399),
        dict(gpu_temperature_c=88),
        dict(disk_free_bytes=2 * 1024**3 - 1),
    ],
)
def test_admission_rejects(changes):
    with pytest.raises(ImageProviderError):
        sample(**changes).admit(ImageSettings())


@pytest.mark.parametrize(
    "changes", [dict(commit_bytes=512 * 1024**2 - 1), dict(gpu_temperature_c=88)]
)
def test_runtime_stop(changes):
    with pytest.raises(ImageProviderError):
        sample(**changes).monitor(ImageSettings())


def test_runtime_does_not_reapply_idle_threshold():
    sample(ram_mib=3000, gpu_free_mib=900, commit_bytes=512 * 1024**2).monitor(ImageSettings())


def test_guard_requires_verified_release():
    from ai_film_studio.image_provider.infrastructure.resources import (
        IMAGE_ACTIVE,
        IMAGE_UNCERTAINTY,
        ImageResourceSession,
        require_image_idle,
    )

    state: dict[str, object] = {}
    require_image_idle(state.get)
    record = ImageResourceSession(
        session_id="session-1",
        attempt_id="attempt-1",
        request_sha256="a" * 64,
        owner_pid=1,
        port=8189,
        status="starting",
    )
    state[IMAGE_ACTIVE] = record.model_dump()
    with pytest.raises(ImageProviderError):
        require_image_idle(state.get)
    state[IMAGE_ACTIVE] = record.model_copy(update={"status": "released"}).model_dump()
    with pytest.raises(ImageProviderError):
        require_image_idle(state.get)
    state[IMAGE_ACTIVE] = record.model_copy(
        update={"status": "released", "cleanup_verified": True}
    ).model_dump()
    require_image_idle(state.get)
    state[IMAGE_UNCERTAINTY] = {}
    with pytest.raises(ImageProviderError):
        require_image_idle(state.get)


def test_guard_rejects_invalid_record():
    from ai_film_studio.image_provider.infrastructure.resources import require_image_idle

    with pytest.raises(ImageProviderError):
        require_image_idle(lambda name: {} if name == "image-active-session.json" else None)
