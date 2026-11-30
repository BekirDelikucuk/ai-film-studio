"""Unit tests for persistent render artifact metadata."""

import json
from datetime import UTC, datetime
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.render_job import (
    RenderArtifact,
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


def valid_data():

    return {
        "shot_id": "shot-001",
        "cache_key": "a" * 64,
        "file_path": "cache/shot-001.mkv",
        "file_hash": "b" * 64,
        "frame_count": 24,
        "duration_seconds": Decimal("1"),
        "file_size_bytes": 4096,
        "renderer_version": "1.0",
        "ffmpeg_version": "9.1",
        "created_at": CREATED,
    }


def test_valid_artifact():

    artifact = RenderArtifact.model_validate(valid_data())

    assert artifact.shot_id == "shot-001"
    assert artifact.frame_count == 24
    assert artifact.file_size_bytes == 4096
    assert artifact.duration_seconds == Decimal("1")


@pytest.mark.parametrize(
    ("frames", "expected"),
    [
        (1, "0.041666666667"),
        (2, "0.083333333333"),
        (3, "0.125000000000"),
        (13, "0.541666666667"),
        (24, "1.000000000000"),
        (120, "5.000000000000"),
        (1440, "60.000000000000"),
        (1680, "70.000000000000"),
        (14400, "600.000000000000"),
    ],
)
def test_canonical_duration(frames, expected):

    actual = canonical_duration(frames)

    assert actual == Decimal(expected)
    assert str(actual) == expected


def test_duration_independent_of_decimal_precision():

    with localcontext() as context:
        context.prec = 6

        assert canonical_duration(13) == Decimal("0.541666666667")


@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 1.0, "1", None],
)
def test_invalid_canonical_duration(value):

    with pytest.raises(ValueError):
        canonical_duration(value)


@pytest.mark.parametrize(
    "field",
    [
        "shot_id",
        "file_path",
        "renderer_version",
        "ffmpeg_version",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t", None, 1, True],
)
def test_invalid_required_text(field, value):

    data = valid_data()
    data[field] = value

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(data)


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
        " " + "a" * 64,
        None,
        123,
    ],
)
def test_invalid_sha256(field, value):

    data = valid_data()
    data[field] = value

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["frame_count", "file_size_bytes"],
)
@pytest.mark.parametrize(
    "value",
    [0, -1, True, False, 24.0, "24", None],
)
def test_invalid_integer_metadata(field, value):

    data = valid_data()
    data[field] = value

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(data)


@pytest.mark.parametrize(
    "value",
    [
        Decimal("0"),
        Decimal("-1"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        Decimal("0.999999999999"),
        Decimal("1.0000000000001"),
        Decimal("2"),
        1,
        1.0,
        True,
        None,
        "",
        "invalid",
        "1e0",
        "-1",
        " 1 ",
    ],
)
def test_invalid_duration_metadata(value):

    data = valid_data()
    data["duration_seconds"] = value

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(data)


@pytest.mark.parametrize(
    "value",
    [
        Decimal("1"),
        Decimal("1.000"),
        "1",
        "1.000000000000",
    ],
)
def test_duration_normalization(value):

    data = valid_data()
    data["duration_seconds"] = value

    artifact = RenderArtifact.model_validate(data)

    assert str(artifact.duration_seconds) == ("1.000000000000")


def test_missing_required_fields():

    for field in valid_data():
        data = valid_data()
        del data[field]

        with pytest.raises(ValidationError):
            RenderArtifact.model_validate(data)


def test_unknown_field_rejected():

    data = valid_data()
    data["unexpected"] = True

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(data)


def test_artifact_immutable():

    artifact = RenderArtifact.model_validate(valid_data())

    with pytest.raises(ValidationError):
        artifact.frame_count = 100


def test_invalid_instance_revalidated():

    artifact = RenderArtifact.model_validate(valid_data())

    invalid = artifact.model_copy(update={"frame_count": -1})

    with pytest.raises(ValidationError):
        RenderArtifact.model_validate(invalid)


def test_file_existence_not_required():

    data = valid_data()

    data["file_path"] = "nonexistent-directory/nonexistent.mkv"

    artifact = RenderArtifact.model_validate(data)

    assert artifact.file_path == data["file_path"]


def test_serialized_artifact_fields():

    artifact = RenderArtifact.model_validate(valid_data())

    payload = json.loads(artifact.model_dump_json())

    assert set(payload) == set(valid_data())

    assert payload["duration_seconds"] == ("1.000000000000")


def test_unicode_path_round_trip():

    data = valid_data()

    data["file_path"] = "cache/film-\u00f6\u015f.mkv"

    artifact = RenderArtifact.model_validate(data)

    assert RenderArtifact.model_validate_json(artifact.model_dump_json()) == artifact
