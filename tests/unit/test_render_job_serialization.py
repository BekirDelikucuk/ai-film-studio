"""Regression tests for persistent render job timestamps."""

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


def artifact_data():
    return {
        "shot_id": "shot-001",
        "cache_key": "a" * 64,
        "file_path": "cache/shot-001.mkv",
        "file_hash": "b" * 64,
        "frame_count": 13,
        "duration_seconds": canonical_duration(13),
        "file_size_bytes": 1024,
        "renderer_version": "1.0",
        "ffmpeg_version": "9.1",
        "created_at": CREATED,
    }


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


def populated_job():

    artifact = RenderArtifact.model_validate(artifact_data())

    job = RenderJob.model_validate(job_data())

    job = job.transition(
        RenderStatus.VALIDATING,
        updated_at=CREATED,
    )

    job = job.transition(
        RenderStatus.RENDERING,
        updated_at=CREATED,
    )

    return job.record_artifact(
        artifact,
        updated_at=CREATED,
    )


def test_artifact_json_round_trip():

    artifact = RenderArtifact.model_validate(artifact_data())

    restored = RenderArtifact.model_validate_json(artifact.model_dump_json())

    assert restored == artifact


def test_nested_job_json_round_trip():

    job = populated_job()

    restored = RenderJob.model_validate_json(job.model_dump_json())

    assert restored == job

    assert isinstance(
        restored.artifacts,
        tuple,
    )

    assert isinstance(
        restored.artifacts[0].created_at,
        datetime,
    )

    assert restored.artifacts[0].created_at == CREATED


def test_json_dictionary_round_trip():

    job = populated_job()

    payload = json.loads(job.model_dump_json())

    assert RenderJob.model_validate(payload) == job


def test_serialized_utc_timestamps():

    job = populated_job()

    payload = json.loads(job.model_dump_json())

    assert payload["created_at"] == "2026-11-30T12:00:00Z"

    assert payload["artifacts"][0]["created_at"] == "2026-11-30T12:00:00Z"


@pytest.mark.parametrize(
    "timestamp",
    [
        CREATED,
        "2026-11-30T12:00:00Z",
        "2026-11-30T12:00:00+00:00",
        "2026-11-30T15:00:00+03:00",
        "2026-11-30T07:00:00-05:00",
    ],
)
def test_valid_timestamp_normalized(timestamp):

    data = artifact_data()

    data["created_at"] = timestamp

    artifact = RenderArtifact.model_validate(data)

    assert artifact.created_at == CREATED
    assert artifact.created_at.tzinfo is UTC


def test_fractional_timestamp_preserved():

    data = artifact_data()

    data["created_at"] = "2026-11-30T15:00:00.123456+03:00"

    artifact = RenderArtifact.model_validate(data)

    assert artifact.created_at == CREATED.replace(microsecond=123456)


INVALID_TIMESTAMPS = [
    None,
    True,
    False,
    0,
    1700000000,
    1700000000.0,
    "1700000000",
    "",
    " ",
    "invalid",
    "2026-11-30",
    "2026-11-30T12:00:00",
    "2026-11-30 12:00:00Z",
    "2026-02-30T12:00:00Z",
    "2026-11-30T25:00:00Z",
    "2026-11-30T12:00:00+24:00",
    "2026-11-30T12:00:00.1234567Z",
    CREATED.replace(tzinfo=None),
]


@pytest.mark.parametrize(
    "timestamp",
    INVALID_TIMESTAMPS,
)
def test_invalid_artifact_timestamp(timestamp):

    data = artifact_data()

    data["created_at"] = timestamp

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["created_at", "updated_at"],
)
@pytest.mark.parametrize(
    "timestamp",
    INVALID_TIMESTAMPS,
)
def test_invalid_job_timestamp(field, timestamp):

    data = job_data()

    data[field] = timestamp

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


@pytest.mark.parametrize(
    "timestamp",
    [
        "invalid",
        "2026-11-30T12:00:00",
        1700000000,
        True,
        None,
    ],
)
def test_invalid_nested_timestamp(timestamp):

    job = populated_job()

    payload = json.loads(job.model_dump_json())

    payload["artifacts"][0]["created_at"] = timestamp

    with pytest.raises(ValidationError):
        RenderJob.model_validate_json(json.dumps(payload))


def test_updated_timestamp_cannot_move_backwards():

    data = job_data()

    data["updated_at"] = CREATED - timedelta(seconds=1)

    with pytest.raises(ValidationError):
        RenderJob.model_validate(data)


def test_nested_manifest_deterministic_serialization():

    job = populated_job()

    serialized = job.model_dump_json()

    restored = RenderJob.model_validate_json(serialized)

    assert restored.model_dump_json() == serialized
