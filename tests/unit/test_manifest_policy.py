"""Tests for authorized manifest lifecycle updates."""

from datetime import UTC, datetime, timedelta

import pytest

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import ManifestConflictError
from ai_film_studio.domain.manifest_policy import (
    validate_initial_job,
    validate_job_update,
)
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
    canonical_duration,
)

TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def pending():
    return RenderJob(
        schema_version="1.0",
        job_id="job-001",
        storyboard_id="pilot-001",
        storyboard_hash="a" * 64,
        status=RenderStatus.PENDING,
        created_at=TIME,
        updated_at=TIME,
        output_path="output/pilot.mp4",
    )


@pytest.fixture
def validating(pending):
    return pending.transition(
        RenderStatus.VALIDATING,
        updated_at=TIME + timedelta(seconds=1),
    )


@pytest.fixture
def rendering(validating):
    return validating.transition(
        RenderStatus.RENDERING,
        updated_at=TIME + timedelta(seconds=2),
    )


@pytest.fixture
def artifact():
    return RenderArtifact(
        shot_id="shot-001",
        cache_key="b" * 64,
        file_path=".cache/artifacts/example.mkv",
        file_hash="c" * 64,
        frame_count=240,
        duration_seconds=canonical_duration(240),
        file_size_bytes=1024,
        renderer_version="intermediate-renderer-1",
        ffmpeg_version="ffmpeg version test",
        created_at=TIME,
    )


@pytest.fixture
def recorded(rendering, artifact):
    return rendering.record_artifact(
        artifact,
        updated_at=TIME + timedelta(seconds=3),
    )


def test_pending_initial_job(pending):
    validate_initial_job(pending)


def test_nonpending_initial_job(validating):
    with pytest.raises(ManifestConflictError):
        validate_initial_job(validating)


def test_initial_timestamp_mismatch(pending):
    updated = pending.model_copy(
        update={
            "updated_at": TIME + timedelta(seconds=1),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_initial_job(updated)


def test_pending_to_validating(pending, validating):
    validate_job_update(pending, validating)


def test_validating_to_rendering(validating, rendering):
    validate_job_update(validating, rendering)


def test_append_single_artifact(rendering, recorded):
    validate_job_update(rendering, recorded)


def test_complete_lifecycle(pending, validating, rendering, recorded):
    composing = recorded.transition(
        RenderStatus.COMPOSING,
        updated_at=TIME + timedelta(seconds=4),
    )

    verifying = composing.transition(
        RenderStatus.VERIFYING,
        updated_at=TIME + timedelta(seconds=5),
    )

    completed = verifying.transition(
        RenderStatus.COMPLETED,
        updated_at=TIME + timedelta(seconds=6),
    )

    for previous, updated in zip(
        [
            pending,
            validating,
            rendering,
            recorded,
            composing,
            verifying,
        ],
        [
            validating,
            rendering,
            recorded,
            composing,
            verifying,
            completed,
        ],
        strict=True,
    ):
        validate_job_update(previous, updated)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("job_id", "job-002"),
        ("schema_version", "2.0"),
        ("storyboard_id", "different-storyboard"),
        ("storyboard_hash", "d" * 64),
        ("created_at", TIME - timedelta(seconds=1)),
        ("output_path", "output/another.mp4"),
    ],
)
def test_immutable_identity(pending, validating, field, value):
    modified = validating.model_copy(update={field: value})

    with pytest.raises(ManifestConflictError):
        validate_job_update(pending, modified)


def test_skipped_lifecycle_rejected(pending, rendering):
    with pytest.raises(ManifestConflictError):
        validate_job_update(pending, rendering)


def test_backwards_timestamp(pending, validating):
    modified = validating.model_copy(
        update={
            "updated_at": TIME - timedelta(seconds=1),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(pending, modified)


def test_identical_snapshot_update_rejected(pending):
    with pytest.raises(ManifestConflictError):
        validate_job_update(pending, pending)


def test_timestamp_only_update_rejected(rendering):
    modified = rendering.model_copy(
        update={
            "updated_at": TIME + timedelta(seconds=10),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(rendering, modified)


def test_artifact_removal_rejected(recorded):
    modified = recorded.model_copy(
        update={
            "artifacts": (),
            "completed_shots": (),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(recorded, modified)


def test_artifact_replacement_rejected(recorded):
    modified = recorded.model_copy(
        update={
            "artifacts": (recorded.artifacts[0].model_copy(update={"file_hash": "d" * 64}),),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(recorded, modified)


def test_multiple_artifacts_in_one_update_rejected(rendering, recorded, artifact):
    second = artifact.model_copy(update={"shot_id": "shot-002"})

    updated = recorded.record_artifact(
        second,
        updated_at=TIME + timedelta(seconds=4),
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(rendering, updated)


def test_single_additional_artifact_allowed(recorded, artifact):
    second = artifact.model_copy(update={"shot_id": "shot-002"})

    updated = recorded.record_artifact(
        second,
        updated_at=TIME + timedelta(seconds=4),
    )

    validate_job_update(recorded, updated)


def test_append_cannot_modify_previous_artifact(recorded, artifact):
    second = artifact.model_copy(update={"shot_id": "shot-002"})

    updated = recorded.record_artifact(
        second,
        updated_at=TIME + timedelta(seconds=4),
    )

    modified = updated.model_copy(
        update={
            "artifacts": (
                recorded.artifacts[0].model_copy(update={"file_hash": "d" * 64}),
                second,
            ),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(recorded, modified)


@pytest.mark.parametrize(
    "status",
    [RenderStatus.FAILED, RenderStatus.CANCELLED],
)
def test_terminal_transition_preserves_artifacts(recorded, status):
    terminal = recorded.transition(
        status,
        updated_at=TIME + timedelta(seconds=4),
        error_message="Synthetic interruption.",
    )

    validate_job_update(recorded, terminal)

    assert terminal.artifacts == recorded.artifacts


@pytest.mark.parametrize(
    "status",
    [RenderStatus.FAILED, RenderStatus.CANCELLED],
)
def test_terminal_job_cannot_reopen(recorded, status):
    terminal = recorded.transition(
        status,
        updated_at=TIME + timedelta(seconds=4),
        error_message="Synthetic interruption.",
    )

    modified = recorded.model_copy(
        update={
            "updated_at": TIME + timedelta(seconds=5),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(terminal, modified)


def test_status_change_cannot_remove_artifacts(recorded):
    failed = recorded.transition(
        RenderStatus.FAILED,
        updated_at=TIME + timedelta(seconds=4),
        error_message="Synthetic failure.",
    )

    modified = failed.model_copy(
        update={
            "artifacts": (),
            "completed_shots": (),
        }
    )

    with pytest.raises(ManifestConflictError):
        validate_job_update(recorded, modified)
