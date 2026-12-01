"""Strict manifest serialization and ingestion tests."""

import json
from datetime import UTC, datetime

import pytest

from ai_film_studio.domain.errors import ManifestError
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
    canonical_duration,
)
from ai_film_studio.infrastructure.manifest_codec import (
    MAX_MANIFEST_BYTES,
    decode_manifest,
    encode_manifest,
    validate_job_id,
    validate_snapshot,
)


@pytest.fixture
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


@pytest.fixture
def job(job_data):
    return RenderJob.model_validate(job_data)


@pytest.fixture
def artifact():
    return RenderArtifact(
        shot_id="shot-001",
        cache_key="b" * 64,
        file_path=".cache/artifacts/example.mkv",
        file_hash="c" * 64,
        frame_count=13,
        duration_seconds=canonical_duration(13),
        file_size_bytes=1024,
        renderer_version="intermediate-renderer-1",
        ffmpeg_version="ffmpeg version test",
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )


def test_valid_snapshot(job):
    assert validate_snapshot(job) == job


def test_manifest_round_trip(job):
    assert (
        decode_manifest(
            encode_manifest(job),
            expected_job_id=job.job_id,
        )
        == job
    )


def test_deterministic_encoding(job):
    assert encode_manifest(job) == encode_manifest(job)


def test_manifest_uses_utf8_bytes(job):
    content = encode_manifest(job)

    assert isinstance(content, bytes)
    assert content.endswith(b"\n")
    assert json.loads(content)["schema_version"] == "1.0"


def test_unicode_path_preserved(job_data):
    job_data["output_path"] = "output/film-\u00e7\u0131kt\u0131.mp4"

    job = RenderJob.model_validate(job_data)

    content = encode_manifest(job)

    assert job.output_path.encode("utf-8") in content

    assert (
        decode_manifest(
            content,
            expected_job_id=job.job_id,
        )
        == job
    )


def test_nested_artifact_round_trip(job_data, artifact):
    job_data.update(
        status="rendering",
        completed_shots=["shot-001"],
        artifacts=[artifact],
    )

    job = RenderJob.model_validate(job_data)

    encoded = encode_manifest(job)

    assert isinstance(
        json.loads(encoded)["artifacts"][0]["duration_seconds"],
        str,
    )

    assert (
        decode_manifest(
            encoded,
            expected_job_id=job.job_id,
        )
        == job
    )


@pytest.mark.parametrize(
    "value",
    [
        "a",
        "job-001",
        "job_001",
        "123",
        "a" * 64,
        "com10",
        "lpt10",
    ],
)
def test_valid_job_ids(value):
    assert validate_job_id(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "Job-001",
        "../escape",
        "job/001",
        "job\\001",
        "job:001",
        "job.",
        "job ",
        "-job",
        "_job",
        "a" * 65,
        "job\n001",
        "job\x00",
        "job\u0131",
        None,
        1,
        True,
        "con",
        "prn",
        "aux",
        "nul",
        *[f"com{i}" for i in range(1, 10)],
        *[f"lpt{i}" for i in range(1, 10)],
    ],
)
def test_invalid_job_ids(value):
    with pytest.raises(ManifestError):
        validate_job_id(value)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\xff\xfe",
        b"not-json",
        b"[]",
        b"null",
        b"true",
        b"123",
        b'"manifest"',
        b'{"job_id":',
        b'{"job_id":"a","job_id":"b"}',
        b'{"nested":{"key":1,"key":2}}',
        b'{"value":NaN}',
        b'{"value":Infinity}',
        b'{"value":-Infinity}',
        b"\xef\xbb\xbf{}",
        b"{}{}",
        b"[" * 2000 + b"]" * 2000,
        b"x" * (MAX_MANIFEST_BYTES + 1),
        "{}",
        None,
    ],
)
def test_invalid_manifest_content(content):
    with pytest.raises(ManifestError):
        decode_manifest(
            content,
            expected_job_id="job-001",
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "2.0"),
        ("storyboard_hash", "invalid"),
        ("status", "unknown"),
        ("created_at", "2026-12-01T12:00:00"),
        ("created_at", "2026-12-01T12:00:00+00:60"),
        ("created_at", "0001-01-01T00:00:00+01:00"),
        ("updated_at", "2020-01-01T00:00:00Z"),
        ("output_path", ""),
        ("completed_shots", ["shot-001"]),
        ("artifacts", [{}]),
        ("unexpected", True),
    ],
)
def test_invalid_domain_payload(job_data, field, value):
    job_data[field] = value

    with pytest.raises(ManifestError):
        decode_manifest(
            json.dumps(job_data).encode("utf-8"),
            expected_job_id="job-001",
        )


def test_wrong_requested_job_identity(job):
    with pytest.raises(
        ManifestError,
        match="identity mismatch",
    ):
        decode_manifest(
            encode_manifest(job),
            expected_job_id="job-002",
        )


def test_invalid_requested_job_identity(job):
    with pytest.raises(ManifestError):
        decode_manifest(
            encode_manifest(job),
            expected_job_id="../escape",
        )


@pytest.mark.parametrize("value", [None, {}, "job", 1])
def test_invalid_snapshot_type(value):
    with pytest.raises(ManifestError):
        encode_manifest(value)


def test_invalid_snapshot_instance(job):
    invalid = job.model_copy(update={"storyboard_hash": "invalid"})

    with pytest.raises(ManifestError):
        encode_manifest(invalid)


def test_unsafe_snapshot_job_id(job):
    invalid = job.model_copy(update={"job_id": "../escape"})

    with pytest.raises(ManifestError):
        encode_manifest(invalid)


def test_oversized_snapshot_rejected(job):
    oversized = job.model_copy(
        update={
            "output_path": "x" * MAX_MANIFEST_BYTES,
        }
    )

    with pytest.raises(
        ManifestError,
        match="size",
    ):
        encode_manifest(oversized)


def test_nested_invalid_artifact_rejected(job_data, artifact):
    invalid = artifact.model_dump(mode="json")
    invalid["frame_count"] = True

    job_data.update(
        status="rendering",
        completed_shots=["shot-001"],
        artifacts=[invalid],
    )

    with pytest.raises(ManifestError):
        decode_manifest(
            json.dumps(job_data).encode("utf-8"),
            expected_job_id="job-001",
        )


def test_nested_duplicate_key_rejected(job_data, artifact):
    job_data.update(
        status="rendering",
        completed_shots=["shot-001"],
        artifacts=[artifact.model_dump(mode="json")],
    )

    content = json.dumps(job_data).replace(
        '"frame_count": 13',
        '"frame_count": 13, "frame_count": 13',
        1,
    )

    with pytest.raises(ManifestError):
        decode_manifest(
            content.encode("utf-8"),
            expected_job_id="job-001",
        )
