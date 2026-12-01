"""Tests for persistent cached artifact metadata."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.cache_artifact import (
    CachedArtifactMetadata,
)


@pytest.fixture
def metadata_data():

    return {
        "schema_version": "1.0",
        "cache_key": "a" * 64,
        "file_hash": "b" * 64,
        "frame_count": 240,
        "file_size_bytes": 102400,
        "renderer_version": "intermediate-renderer-1",
        "ffmpeg_version": "ffmpeg version test",
        "created_at": "2026-12-01T12:00:00Z",
    }


def test_valid_metadata(metadata_data):

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    assert metadata.frame_count == 240

    assert metadata.duration_seconds == Decimal("10.000000000000")


def test_json_round_trip(metadata_data):

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    assert CachedArtifactMetadata.model_validate_json(metadata.model_dump_json()) == metadata


def test_json_dictionary_round_trip(metadata_data):

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    assert CachedArtifactMetadata.model_validate(metadata.model_dump(mode="json")) == metadata


def test_deterministic_serialization(metadata_data):

    first = CachedArtifactMetadata.model_validate(metadata_data)

    second = CachedArtifactMetadata.model_validate(dict(reversed(list(metadata_data.items()))))

    assert first.model_dump_json() == second.model_dump_json()


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 24, 120, 240, 1440, 14400],
)
def test_canonical_duration(metadata_data, frames):

    from ai_film_studio.domain.render_job import (
        canonical_duration,
    )

    metadata_data["frame_count"] = frames

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    assert metadata.duration_seconds == canonical_duration(frames)


@pytest.mark.parametrize(
    "field",
    ["frame_count", "file_size_bytes"],
)
@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 1.0, "1", None],
)
def test_invalid_integer_fields(metadata_data, field, value):

    metadata_data[field] = value

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


@pytest.mark.parametrize(
    "field",
    ["cache_key", "file_hash"],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        "../artifact",
        None,
        1,
    ],
)
def test_invalid_digest(metadata_data, field, value):

    metadata_data[field] = value

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


@pytest.mark.parametrize(
    "field",
    ["renderer_version", "ffmpeg_version"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\n", None, 1, True],
)
def test_invalid_version(metadata_data, field, value):

    metadata_data[field] = value

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


@pytest.mark.parametrize(
    "value",
    ["0.9", "2.0", "", 1, None],
)
def test_invalid_schema(metadata_data, value):

    metadata_data["schema_version"] = value

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-01T12:00:00Z",
        "2026-12-01T15:00:00+03:00",
        "2026-12-01T07:00:00-05:00",
        datetime(
            2026,
            12,
            1,
            12,
            0,
            tzinfo=UTC,
        ),
    ],
)
def test_timestamp_normalization(metadata_data, value):

    metadata_data["created_at"] = value

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    assert metadata.created_at == datetime(
        2026,
        12,
        1,
        12,
        0,
        tzinfo=UTC,
    )

    assert metadata.created_at.tzinfo is UTC


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        1700000000,
        "",
        "invalid",
        "2026-12-01",
        "2026-12-01T12:00:00",
        "2026-12-01 12:00:00Z",
        "2026-12-01T12:00:00+00:60",
        "2026-12-01T12:00:00+24:00",
        "2026-02-30T12:00:00Z",
        "0001-01-01T00:00:00+01:00",
        "9999-12-31T23:59:59-01:00",
        datetime(2026, 12, 1),
    ],
)
def test_invalid_timestamp(metadata_data, value):

    metadata_data["created_at"] = value

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


@pytest.mark.parametrize(
    "field",
    [
        "shot_id",
        "storyboard_id",
        "file_path",
        "duration_seconds",
        "unknown",
    ],
)
def test_extra_fields_rejected(metadata_data, field):

    metadata_data[field] = "unexpected"

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "cache_key",
        "file_hash",
        "frame_count",
        "file_size_bytes",
        "renderer_version",
        "ffmpeg_version",
        "created_at",
    ],
)
def test_missing_required_field(metadata_data, field):

    del metadata_data[field]

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(metadata_data)


def test_metadata_is_frozen(metadata_data):

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    with pytest.raises(ValidationError):
        metadata.frame_count = 480


def test_invalid_instance_revalidated(metadata_data):

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    invalid = metadata.model_copy(update={"frame_count": 0})

    with pytest.raises(ValidationError):
        CachedArtifactMetadata.model_validate(invalid)


def test_derived_duration_not_serialized(metadata_data):

    metadata = CachedArtifactMetadata.model_validate(metadata_data)

    assert "duration_seconds" not in (metadata.model_dump())
