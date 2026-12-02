"""Contract tests for the versioned episode brief."""

from importlib import import_module

import pytest
from pydantic import ValidationError


@pytest.fixture
def payload() -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "episode_id": "pilot-1",
        "title": "  Cafe\u0301  ",
        "premise": "An operator receives a signal.",
        "genre": "Science fiction",
        "tone": "Suspenseful",
        "language": "en",
        "target_duration_frames": 120,
        "target_shot_count": 5,
    }


def validate(payload: dict[str, object]):
    return import_module(
        "ai_film_studio.storyboard.domain.episode_brief"
    ).EpisodeBrief.model_validate(payload)


def test_materialize_defaults_and_normalize(payload: dict[str, object]) -> None:
    brief = validate(payload)
    assert brief.title == "Caf\u00e9"
    assert brief.visual_style == "photorealistic cinematic"
    assert brief.creative_constraints == ()
    assert brief.model_dump(mode="json")["creative_constraints"] == []
    with pytest.raises(ValidationError):
        brief.title = "Changed"


@pytest.mark.parametrize(
    ("frames", "shots"),
    [(120, 1), (120, 5), (576, 24), (2880, 24)],
)
def test_valid_frame_budgets(payload: dict[str, object], frames: int, shots: int) -> None:
    brief = validate({**payload, "target_duration_frames": frames, "target_shot_count": shots})
    assert (brief.target_duration_frames, brief.target_shot_count) == (frames, shots)


@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "episode_id",
        "title",
        "premise",
        "genre",
        "tone",
        "language",
        "target_duration_frames",
        "target_shot_count",
    ],
)
def test_required_fields(payload: dict[str, object], field: str) -> None:
    del payload[field]
    with pytest.raises(ValidationError):
        validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("schema_version", "2.0"),
        ("episode_id", "../pilot"),
        ("episode_id", "-pilot"),
        ("episode_id", "Pilot"),
        ("episode_id", "pilot-"),
        ("episode_id", "pilot\n"),
        ("episode_id", "a" * 65),
        ("title", "  "),
        ("title", "a" * 161),
        ("premise", "a" * 2001),
        ("genre", "a" * 81),
        ("tone", "a" * 121),
        ("visual_style", "a" * 241),
        ("language", "tr"),
        ("creative_constraints", ["a"] * 9),
        ("creative_constraints", ["a" * 241]),
        ("creative_constraints", [" "]),
        ("creative_constraints", {"a"}),
        ("creative_constraints", [1]),
        ("target_duration_frames", 119),
        ("target_duration_frames", 2881),
        ("target_duration_frames", 120.0),
        ("target_duration_frames", "120"),
        ("target_shot_count", 0),
        ("target_shot_count", 25),
        ("target_shot_count", True),
        ("target_shot_count", 6),
        ("unexpected", 1),
    ],
)
def test_reject_invalid_fields(payload: dict[str, object], field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        validate({**payload, field: value})


def test_accept_maximum_field_lengths(payload: dict[str, object]) -> None:
    constraints = ["  " + "a" * 240 + "  "] * 8
    brief = validate(
        {
            **payload,
            "episode_id": "a" * 64,
            "title": " " + "a" * 160,
            "premise": "a" * 2000,
            "genre": "a" * 80,
            "tone": "a" * 120,
            "visual_style": "a" * 240,
            "creative_constraints": constraints,
        }
    )
    assert brief.creative_constraints == ("a" * 240,) * 8
