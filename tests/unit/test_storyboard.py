"""Unit tests for the Storyboard domain model."""

import json

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.models import Shot, Storyboard


def valid_storyboard_data() -> dict[str, object]:
    """Return a fresh valid storyboard input."""
    return {
        "schema_version": "1.0",
        "storyboard_id": "storyboard-001",
        "title": "Test Storyboard",
        "shots": [
            {
                "shot_id": "shot-002",
                "image_path": "assets/image2.png",
                "duration_frames": 120,
                "camera_motion": "static",
            },
            {
                "shot_id": "shot-001",
                "image_path": "assets/image1.png",
                "duration_frames": 180,
                "camera_motion": "pan_left",
            },
        ],
    }


def test_valid_storyboard() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert storyboard.schema_version == "1.0"
    assert storyboard.storyboard_id == "storyboard-001"
    assert storyboard.title == "Test Storyboard"


def test_shot_count() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert storyboard.shot_count == 2


def test_total_frames() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert storyboard.total_frames == 300


def test_total_duration_seconds() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert storyboard.total_duration_seconds == 12.5


def test_list_to_tuple_conversion() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert isinstance(storyboard.shots, tuple)
    assert all(isinstance(shot, Shot) for shot in storyboard.shots)


def test_original_shot_order_preserved() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert [shot.shot_id for shot in storyboard.shots] == ["shot-002", "shot-001"]


def test_nested_camera_motion_conversion() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert storyboard.shots[0].camera_motion is CameraMotion.STATIC
    assert storyboard.shots[1].camera_motion is CameraMotion.PAN_LEFT


def test_existing_shot_instances() -> None:
    shot = Shot(
        shot_id="shot-001",
        image_path="assets/image.png",
        duration_frames=24,
    )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="storyboard-001",
        title="Test Storyboard",
        shots=(shot,),
    )

    assert storyboard.shots == (shot,)


def test_single_shot_storyboard() -> None:
    data = valid_storyboard_data()
    data["shots"] = [
        {
            "shot_id": "shot-001",
            "image_path": "assets/image.png",
            "duration_frames": 1,
        }
    ]

    storyboard = Storyboard.model_validate(data)

    assert storyboard.shot_count == 1
    assert storyboard.total_frames == 1
    assert storyboard.total_duration_seconds == pytest.approx(1 / 24)


def test_json_round_trip() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    restored = Storyboard.model_validate_json(storyboard.model_dump_json())

    assert restored == storyboard


def test_json_shots_are_array() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    serialized = json.loads(storyboard.model_dump_json())

    assert isinstance(serialized["shots"], list)


def test_serialized_required_fields() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    assert set(storyboard.model_dump()) == {
        "schema_version",
        "storyboard_id",
        "title",
        "shots",
    }


def test_derived_properties_excluded() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    derived_fields = {
        "shot_count",
        "total_frames",
        "total_duration_seconds",
    }

    assert derived_fields.isdisjoint(storyboard.model_dump())

    assert derived_fields.isdisjoint(json.loads(storyboard.model_dump_json()))


@pytest.mark.parametrize(
    "version",
    ["0.9", "1.1", "2.0", "", None, 1],
)
def test_unsupported_schema_versions(
    version: object,
) -> None:
    data = valid_storyboard_data()
    data["schema_version"] = version

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["storyboard_id", "title"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", "\t\n", None, 123],
)
def test_invalid_required_text(
    field: str,
    value: object,
) -> None:
    data = valid_storyboard_data()
    data[field] = value

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["schema_version", "storyboard_id", "title", "shots"],
)
def test_missing_required_fields(field: str) -> None:
    data = valid_storyboard_data()
    del data[field]

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


@pytest.mark.parametrize(
    "value",
    [[], (), None, {}, "invalid", 123],
)
def test_invalid_shot_collections(
    value: object,
) -> None:
    data = valid_storyboard_data()
    data["shots"] = value

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


def test_duplicate_shot_ids_rejected() -> None:
    data = valid_storyboard_data()

    data["shots"] = [
        {
            "shot_id": "duplicate",
            "image_path": "assets/image1.png",
            "duration_frames": 120,
        },
        {
            "shot_id": "duplicate",
            "image_path": "assets/image2.png",
            "duration_frames": 180,
        },
    ]

    with pytest.raises(
        ValidationError,
        match="Duplicate shot ID",
    ):
        Storyboard.model_validate(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("duration_frames", 0),
        ("duration_frames", True),
        ("duration_frames", 24.0),
        ("camera_motion", "invalid"),
        ("image_path", ""),
        ("shot_id", ""),
        ("unknown_field", True),
    ],
)
def test_invalid_nested_shot(
    field: str,
    value: object,
) -> None:
    data = valid_storyboard_data()

    shot_data: dict[str, object] = {
        "shot_id": "shot-001",
        "image_path": "assets/image.png",
        "duration_frames": 24,
    }

    shot_data[field] = value
    data["shots"] = [shot_data]

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


def test_unknown_fields_rejected() -> None:
    data = valid_storyboard_data()
    data["unknown_field"] = True

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["shot_count", "total_frames", "total_duration_seconds"],
)
def test_derived_input_fields_rejected(
    field: str,
) -> None:
    data = valid_storyboard_data()
    data[field] = 100

    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


def test_storyboard_is_immutable() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    with pytest.raises(ValidationError):
        storyboard.title = "Modified title"

    assert storyboard.title == "Test Storyboard"


def test_shot_collection_cannot_be_replaced() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    with pytest.raises(ValidationError):
        storyboard.shots = ()

    assert storyboard.shot_count == 2


def test_nested_shot_is_immutable() -> None:
    storyboard = Storyboard.model_validate(valid_storyboard_data())

    with pytest.raises(ValidationError):
        storyboard.shots[0].duration_frames = 999

    assert storyboard.shots[0].duration_frames == 120
