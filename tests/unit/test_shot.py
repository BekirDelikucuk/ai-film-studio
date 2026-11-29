"""Unit tests for the Shot domain model."""

import json

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.models import Shot


def valid_shot_data() -> dict[str, object]:
    """Return a fresh valid shot input dictionary."""
    return {
        "shot_id": "shot-001",
        "image_path": "assets/test.png",
        "duration_frames": 240,
    }


def test_valid_shot() -> None:
    shot = Shot.model_validate(valid_shot_data())

    assert shot.shot_id == "shot-001"
    assert shot.image_path == "assets/test.png"
    assert shot.duration_frames == 240


def test_shot_defaults() -> None:
    shot = Shot.model_validate(valid_shot_data())

    assert shot.audio_path is None
    assert shot.camera_motion is CameraMotion.STATIC


def test_derived_properties() -> None:
    shot = Shot.model_validate(valid_shot_data())

    assert shot.frame_count == 240
    assert shot.duration_seconds == 10.0
    assert shot.has_audio is False


def test_shot_with_audio() -> None:
    data = valid_shot_data()
    data["audio_path"] = "assets/test.wav"

    shot = Shot.model_validate(data)

    assert shot.audio_path == "assets/test.wav"
    assert shot.has_audio is True


def test_explicit_null_audio() -> None:
    data = valid_shot_data()
    data["audio_path"] = None

    shot = Shot.model_validate(data)

    assert shot.audio_path is None
    assert shot.has_audio is False


def test_single_frame_duration() -> None:
    data = valid_shot_data()
    data["duration_frames"] = 1

    shot = Shot.model_validate(data)

    assert shot.frame_count == 1
    assert shot.duration_seconds == pytest.approx(1 / 24)


@pytest.mark.parametrize(
    "value",
    [0, -1, 240.0, 24.5, "240", True, False, None],
)
def test_invalid_duration_frames(value: object) -> None:
    data = valid_shot_data()
    data["duration_frames"] = value

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["shot_id", "image_path", "audio_path"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t\n"],
)
def test_empty_text_fields(field: str, value: str) -> None:
    data = valid_shot_data()
    data[field] = value

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shot_id", None),
        ("shot_id", 123),
        ("image_path", None),
        ("image_path", 123),
        ("audio_path", 123),
    ],
)
def test_invalid_text_types(
    field: str,
    value: object,
) -> None:
    data = valid_shot_data()
    data[field] = value

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


@pytest.mark.parametrize("motion", list(CameraMotion))
def test_valid_camera_motion_strings(
    motion: CameraMotion,
) -> None:
    data = valid_shot_data()
    data["camera_motion"] = motion.value

    shot = Shot.model_validate(data)

    assert shot.camera_motion is motion


@pytest.mark.parametrize("motion", list(CameraMotion))
def test_camera_motion_enum_instances(
    motion: CameraMotion,
) -> None:
    data = valid_shot_data()
    data["camera_motion"] = motion

    shot = Shot.model_validate(data)

    assert shot.camera_motion is motion


@pytest.mark.parametrize(
    "value",
    ["invalid", "STATIC", "", None, 123],
)
def test_invalid_camera_motion(value: object) -> None:
    data = valid_shot_data()
    data["camera_motion"] = value

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["shot_id", "image_path", "duration_frames"],
)
def test_missing_required_fields(field: str) -> None:
    data = valid_shot_data()
    del data[field]

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


def test_unknown_fields_rejected() -> None:
    data = valid_shot_data()
    data["unknown_field"] = True

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


def test_shot_is_immutable() -> None:
    shot = Shot.model_validate(valid_shot_data())

    with pytest.raises(ValidationError):
        shot.duration_frames = 480

    assert shot.duration_frames == 240


def test_json_round_trip() -> None:
    data = valid_shot_data()
    data["audio_path"] = "assets/test.wav"
    data["camera_motion"] = "zoom_in"

    shot = Shot.model_validate(data)

    restored = Shot.model_validate_json(
        shot.model_dump_json(),
    )

    assert restored == shot
    assert restored.camera_motion is CameraMotion.ZOOM_IN


def test_derived_properties_excluded() -> None:
    shot = Shot.model_validate(valid_shot_data())

    derived_fields = {
        "frame_count",
        "duration_seconds",
        "has_audio",
    }

    assert derived_fields.isdisjoint(shot.model_dump())
    assert derived_fields.isdisjoint(json.loads(shot.model_dump_json()))


@pytest.mark.parametrize(
    "field",
    ["frame_count", "duration_seconds", "has_audio"],
)
def test_derived_input_fields_rejected(field: str) -> None:
    data = valid_shot_data()
    data[field] = 10

    with pytest.raises(ValidationError):
        Shot.model_validate(data)


def test_original_paths_preserved() -> None:
    data = valid_shot_data()
    data["image_path"] = "assets/My Image.png"
    data["audio_path"] = "assets/My Audio.wav"

    shot = Shot.model_validate(data)

    assert shot.image_path == "assets/My Image.png"
    assert shot.audio_path == "assets/My Audio.wav"


def test_serialized_shot_contract() -> None:
    shot = Shot.model_validate(valid_shot_data())

    assert shot.model_dump(mode="json") == {
        "shot_id": "shot-001",
        "image_path": "assets/test.png",
        "audio_path": None,
        "duration_frames": 240,
        "camera_motion": "static",
    }
