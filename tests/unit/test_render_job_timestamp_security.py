"""Security boundary tests for persistent job timestamps."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
    canonical_duration,
)


def job_data():

    return {
        "schema_version": "1.0",
        "job_id": "job-001",
        "storyboard_id": "pilot-001",
        "storyboard_hash": "a" * 64,
        "status": "pending",
        "created_at": "2026-12-01T12:00:00Z",
        "updated_at": "2026-12-01T12:00:00Z",
        "output_path": "output/pilot.mp4",
    }


def artifact_data():

    return {
        "shot_id": "shot-001",
        "cache_key": "b" * 64,
        "file_path": ".cache/artifact.mkv",
        "file_hash": "c" * 64,
        "frame_count": 24,
        "duration_seconds": canonical_duration(24),
        "file_size_bytes": 1024,
        "renderer_version": "intermediate-renderer-1",
        "ffmpeg_version": "ffmpeg version test",
        "created_at": "2026-12-01T12:00:00Z",
    }


INVALID_TIMESTAMPS = [
    "2026-12-01T12:00:00+00:60",
    "2026-12-01T12:00:00-00:60",
    "2026-12-01T12:00:00+01:99",
    "2026-12-01T12:00:00+24:00",
    "2026-12-01T12:00:00-24:00",
    "0001-01-01T00:00:00+01:00",
    "9999-12-31T23:59:59-01:00",
]


@pytest.mark.parametrize("field", ["created_at", "updated_at"])
@pytest.mark.parametrize("value", INVALID_TIMESTAMPS)
def test_job_rejects_invalid_offset_or_overflow(field, value):

    payload = job_data()
    payload[field] = value

    with pytest.raises(ValidationError):
        RenderJob.model_validate(payload)


@pytest.mark.parametrize("value", INVALID_TIMESTAMPS)
def test_artifact_rejects_invalid_offset_or_overflow(value):

    payload = artifact_data()
    payload["created_at"] = value

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(payload)


@pytest.mark.parametrize("value", INVALID_TIMESTAMPS)
def test_nested_artifact_invalid_timestamp(value):

    payload = job_data()

    artifact = artifact_data()
    artifact["created_at"] = value

    payload.update(
        status="rendering",
        completed_shots=["shot-001"],
        artifacts=[artifact],
    )

    with pytest.raises(ValidationError):
        RenderJob.model_validate(payload)


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-01T12:00:00Z",
        "2026-12-01T17:30:00+05:30",
        "2026-12-01T08:30:00-03:30",
        "2026-12-01T12:45:00+00:45",
    ],
)
def test_valid_offset_preserved(value):

    payload = job_data()

    payload["created_at"] = value

    job = RenderJob.model_validate(payload)

    assert job.created_at == datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "value",
    [
        None,
        1,
        True,
        "2026-12-01T12:00:00Z",
    ],
)
def test_transition_rejects_invalid_datetime(value):

    job = RenderJob.model_validate(job_data())

    with pytest.raises(ValueError):
        job.transition(
            RenderStatus.VALIDATING,
            updated_at=value,
        )


@pytest.mark.parametrize(
    "value",
    [
        None,
        1,
        True,
        "2026-12-01T12:00:00Z",
    ],
)
def test_artifact_record_rejects_invalid_datetime(value):

    payload = job_data()
    payload["status"] = "rendering"

    job = RenderJob.model_validate(payload)

    artifact = RenderArtifact.model_validate(artifact_data())

    with pytest.raises(ValueError):
        job.record_artifact(
            artifact,
            updated_at=value,
        )
