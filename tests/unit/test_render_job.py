"""Unit tests for immutable render job lifecycle and progress."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
    canonical_duration,
)

CREATED = datetime(
    2026,
    11,
    30,
    12,
    0,
    0,
    tzinfo=UTC,
)

LATER = CREATED + timedelta(seconds=1)

TERMINAL = {
    RenderStatus.COMPLETED,
    RenderStatus.FAILED,
    RenderStatus.CANCELLED,
}

NORMAL = (
    RenderStatus.PENDING,
    RenderStatus.VALIDATING,
    RenderStatus.RENDERING,
    RenderStatus.COMPOSING,
    RenderStatus.VERIFYING,
    RenderStatus.COMPLETED,
)

ALLOWED = {(source, target) for source, target in zip(NORMAL[:-1], NORMAL[1:], strict=True)}

ALLOWED.update(
    (source, target)
    for source in NORMAL[:-1]
    for target in (
        RenderStatus.FAILED,
        RenderStatus.CANCELLED,
    )
)


def artifact(shot_id="shot-001", frames=24):

    return RenderArtifact(
        shot_id=shot_id,
        cache_key="a" * 64,
        file_path=f"cache/{shot_id}.mkv",
        file_hash="b" * 64,
        frame_count=frames,
        duration_seconds=canonical_duration(frames),
        file_size_bytes=4096,
        renderer_version="1.0",
        ffmpeg_version="9.1",
        created_at=CREATED,
    )


def job_data():

    return {
        "schema_version": "1.0",
        "job_id": "job-001",
        "storyboard_id": "pilot-001",
        "storyboard_hash": "c" * 64,
        "status": RenderStatus.PENDING,
        "created_at": CREATED,
        "updated_at": CREATED,
        "output_path": "output/final.mp4",
    }


def job_in_state(status, populated=False):

    data = job_data()
    data["status"] = status

    if status == RenderStatus.FAILED:
        data["error_message"] = "Render failed."

    if populated or status in {
        RenderStatus.RENDERING,
        RenderStatus.COMPOSING,
        RenderStatus.VERIFYING,
        RenderStatus.COMPLETED,
    }:
        data["completed_shots"] = ["shot-001"]
        data["artifacts"] = [artifact()]

    return RenderJob.model_validate(data)


def test_pending_job_defaults():

    job = RenderJob.model_validate(job_data())

    assert job.status == RenderStatus.PENDING
    assert job.completed_shots == ()
    assert job.artifacts == ()
    assert job.failed_shot_id is None
    assert job.error_message is None
    assert job.completed_shot_count == 0
    assert job.completed_frame_count == 0
    assert not job.is_terminal


@pytest.mark.parametrize(
    "source",
    list(RenderStatus),
)
@pytest.mark.parametrize(
    "target",
    list(RenderStatus),
)
def test_lifecycle_transition_matrix(source, target):

    job = job_in_state(source)

    kwargs = {"updated_at": LATER}

    if target == RenderStatus.FAILED:
        kwargs["error_message"] = "Synthetic failure."

    if (source, target) in ALLOWED:
        result = job.transition(
            target,
            **kwargs,
        )

        assert result.status == target
        assert result.updated_at == LATER
        assert result.job_id == job.job_id
        assert result.artifacts == job.artifacts
        assert result.completed_shots == job.completed_shots
        assert job.status == source

    else:
        with pytest.raises(ValueError):
            job.transition(
                target,
                **kwargs,
            )


@pytest.mark.parametrize(
    "status",
    list(RenderStatus),
)
def test_terminal_status(status):

    job = job_in_state(status)

    assert job.is_terminal == (status in TERMINAL)


@pytest.mark.parametrize(
    "status",
    list(RenderStatus),
)
def test_status_string_conversion(status):

    job = job_in_state(status)

    data = job.model_dump()
    data["status"] = status.value

    restored = RenderJob.model_validate(data)

    assert restored.status is status


@pytest.mark.parametrize(
    "value",
    [
        "",
        "invalid",
        "PENDING",
        None,
        True,
        1,
    ],
)
def test_invalid_status(value):

    data = job_data()
    data["status"] = value

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["job_id", "storyboard_id", "output_path"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t", None, 1, True],
)
def test_invalid_required_text(field, value):

    data = job_data()
    data[field] = value

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "z" * 64,
        None,
        123,
    ],
)
def test_invalid_storyboard_hash(value):

    data = job_data()
    data["storyboard_hash"] = value

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "version",
    ["", "0.9", "1.1", "2.0", 1.0, None],
)
def test_invalid_schema_version(version):

    data = job_data()
    data["schema_version"] = version

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_schema_version_required():

    data = job_data()
    del data["schema_version"]

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_unknown_field_rejected():

    data = job_data()
    data["unexpected"] = True

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_job_immutable():

    job = RenderJob.model_validate(job_data())

    with pytest.raises(ValidationError):
        job.status = RenderStatus.COMPLETED


def test_duplicate_completed_shots():

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        completed_shots=["shot-001", "shot-001"],
        artifacts=[artifact()],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_duplicate_artifact_shot_ids():

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        completed_shots=["shot-001"],
        artifacts=[artifact(), artifact()],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "value",
    ["", " ", None, 1, True],
)
def test_invalid_completed_shot_id(value):

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        completed_shots=[value],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["completed_shots", "artifacts"],
)
@pytest.mark.parametrize(
    "value",
    [None, "invalid", {}, 1, True, set()],
)
def test_invalid_collections(field, value):

    data = job_data()
    data[field] = value

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_missing_artifact_record():

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        completed_shots=["shot-001"],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_unlisted_artifact_record():

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        artifacts=[artifact()],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_mismatched_artifact_identity():

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        completed_shots=["shot-002"],
        artifacts=[artifact()],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_pending_job_cannot_have_artifacts():

    data = job_data()

    data.update(
        completed_shots=["shot-001"],
        artifacts=[artifact()],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "status",
    [
        RenderStatus.COMPOSING,
        RenderStatus.VERIFYING,
        RenderStatus.COMPLETED,
    ],
)
def test_late_state_requires_artifacts(status):

    data = job_data()
    data["status"] = status

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "value",
    [None, "", " ", "\t"],
)
def test_failed_state_requires_error(value):

    data = job_data()

    data.update(
        status=RenderStatus.FAILED,
        error_message=value,
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "status",
    [value for value in RenderStatus if value != RenderStatus.FAILED],
)
def test_failed_shot_only_allowed_in_failed_state(
    status,
):

    job = job_in_state(status)

    data = job.model_dump()
    data["failed_shot_id"] = "shot-002"

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "status",
    [
        value
        for value in RenderStatus
        if value
        not in {
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }
    ],
)
def test_unexpected_error_message(status):

    job = job_in_state(status)

    data = job.model_dump()
    data["error_message"] = "Unexpected error."

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["failed_shot_id", "error_message"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t", True, 1],
)
def test_invalid_optional_text(field, value):

    job = job_in_state(RenderStatus.FAILED)

    data = job.model_dump()
    data[field] = value

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_failed_shot_cannot_be_completed():

    job = job_in_state(
        RenderStatus.FAILED,
        populated=True,
    )

    data = job.model_dump()
    data["failed_shot_id"] = "shot-001"

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_failure_preserves_completed_artifacts():

    job = job_in_state(RenderStatus.RENDERING)

    failed = job.transition(
        RenderStatus.FAILED,
        updated_at=LATER,
        error_message="Next shot failed.",
        failed_shot_id="shot-002",
    )

    assert failed.is_terminal
    assert failed.artifacts == job.artifacts
    assert failed.failed_shot_id == "shot-002"
    assert failed.completed_shots == ("shot-001",)


def test_cancellation_preserves_completed_artifacts():

    job = job_in_state(RenderStatus.RENDERING)

    cancelled = job.transition(
        RenderStatus.CANCELLED,
        updated_at=LATER,
    )

    assert cancelled.is_terminal
    assert cancelled.artifacts == job.artifacts


def test_transition_requires_enum():

    job = RenderJob.model_validate(job_data())

    with pytest.raises(ValueError):
        job.transition(
            "validating",
            updated_at=LATER,
        )


def test_transition_timestamp_cannot_move_backwards():

    job = RenderJob.model_validate(job_data())

    with pytest.raises(ValueError):
        job.transition(
            RenderStatus.VALIDATING,
            updated_at=CREATED - timedelta(seconds=1),
        )


def test_transition_requires_aware_datetime():

    job = RenderJob.model_validate(job_data())

    with pytest.raises(ValueError):
        job.transition(
            RenderStatus.VALIDATING,
            updated_at=CREATED.replace(tzinfo=None),
        )


def test_record_multiple_artifacts():

    job = job_in_state(RenderStatus.RENDERING)

    updated = job.record_artifact(
        artifact("shot-002", 13),
        updated_at=LATER,
    )

    assert updated.completed_shots == ("shot-001", "shot-002")

    assert updated.completed_shot_count == 2
    assert updated.completed_frame_count == 37
    assert updated.updated_at == LATER

    assert job.completed_shot_count == 1
    assert job.completed_frame_count == 24


@pytest.mark.parametrize(
    "status",
    [value for value in RenderStatus if value != RenderStatus.RENDERING],
)
def test_record_artifact_requires_rendering(status):

    job = job_in_state(status)

    with pytest.raises(ValueError):
        job.record_artifact(
            artifact("shot-002"),
            updated_at=LATER,
        )


def test_duplicate_artifact_operation():

    job = job_in_state(RenderStatus.RENDERING)

    with pytest.raises(ValueError):
        job.record_artifact(
            artifact("shot-001"),
            updated_at=LATER,
        )


def test_record_artifact_requires_model():

    job = job_in_state(RenderStatus.RENDERING)

    with pytest.raises(ValueError):
        job.record_artifact(
            {},
            updated_at=LATER,
        )


def test_record_artifact_rejects_invalid_instance():

    job = job_in_state(RenderStatus.RENDERING)

    invalid = artifact("shot-002").model_copy(update={"file_hash": "invalid"})

    with pytest.raises(ValidationError):
        job.record_artifact(
            invalid,
            updated_at=LATER,
        )


def test_artifact_record_timestamp_cannot_move_backwards():

    job = job_in_state(RenderStatus.RENDERING)

    with pytest.raises(ValueError):
        job.record_artifact(
            artifact("shot-002"),
            updated_at=CREATED - timedelta(seconds=1),
        )


def test_nested_artifact_instance_revalidated():

    invalid = artifact().model_copy(update={"frame_count": 0})

    data = job_data()

    data.update(
        status=RenderStatus.RENDERING,
        completed_shots=["shot-001"],
        artifacts=[invalid],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_invalid_job_instance_revalidated():

    job = RenderJob.model_validate(job_data())

    invalid = job.model_copy(update={"storyboard_hash": "invalid"})

    with pytest.raises(ValidationError):
        RenderJob.model_validate(invalid)


def test_serialization_preserves_artifact_order():

    job = job_in_state(RenderStatus.RENDERING)

    updated = job.record_artifact(
        artifact("shot-002", 13),
        updated_at=LATER,
    )

    restored = RenderJob.model_validate_json(updated.model_dump_json())

    assert restored == updated
    assert restored.completed_shots == ("shot-001", "shot-002")

    assert tuple(item.shot_id for item in restored.artifacts) == restored.completed_shots


def test_derived_properties_not_serialized():

    job = job_in_state(RenderStatus.RENDERING)

    payload = json.loads(job.model_dump_json())

    assert "completed_shot_count" not in payload
    assert "completed_frame_count" not in payload
    assert "is_terminal" not in payload


def test_shared_cache_key_allowed_for_distinct_shots():

    job = job_in_state(RenderStatus.RENDERING)

    second = artifact("shot-002")

    updated = job.record_artifact(
        second,
        updated_at=LATER,
    )

    assert updated.completed_shot_count == 2

    assert updated.artifacts[0].cache_key == updated.artifacts[1].cache_key
