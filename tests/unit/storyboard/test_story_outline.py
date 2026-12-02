"""Domain contract tests for story outlines and creative inventory."""

import json
from copy import deepcopy
from importlib import import_module
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError
from referencing import Registry, Resource


@pytest.fixture
def outline_payload() -> dict:
    return {
        "schema_version": "1.0",
        "episode_id": "pilot",
        "title": "Signal",
        "language": "en",
        "logline": "A voice interrupts the broadcast.",
        "synopsis": "An operator follows a mysterious signal.",
        "characters": [
            {
                "character_id": "operator",
                "name": "Morgan",
                "appearance": "Tired eyes",
                "wardrobe": "",
                "personality": "",
                "motivation": "",
            }
        ],
        "locations": [
            {
                "location_id": "station",
                "name": "Station",
                "description": "A remote radio station",
                "visual_details": "",
                "lighting": "",
                "atmosphere": "",
            }
        ],
        "story_beats": [{"beat_id": "signal", "phase": "beginning", "summary": "A voice speaks."}],
    }


def validate(payload: dict):
    return import_module(
        "ai_film_studio.storyboard.domain.story_outline"
    ).StoryOutline.model_validate(payload)


def test_inventory_is_ordered_normalized_and_immutable(outline_payload: dict) -> None:
    outline_payload["characters"][0]["name"] = "  Cafe\u0301  "
    outline_payload["story_beats"].append(
        {"beat_id": "end", "phase": "cliffhanger", "summary": "A second voice speaks."}
    )
    outline = validate(outline_payload)
    assert outline.characters[0].name == "Caf\u00e9"
    assert [beat.beat_id for beat in outline.story_beats] == ["signal", "end"]
    assert outline.model_dump(mode="json")["story_beats"] == outline_payload["story_beats"]
    assert isinstance(outline.locations, tuple)
    with pytest.raises(ValidationError):
        outline.locations[0].description = "Changed"


def test_outline_without_characters(outline_payload: dict) -> None:
    outline_payload["characters"] = []
    assert validate(outline_payload).characters == ()


@pytest.mark.parametrize("field", ["characters", "locations", "story_beats"])
def test_reject_duplicate_identifiers(outline_payload: dict, field: str) -> None:
    original = outline_payload[field][0]
    duplicate = deepcopy(original)
    duplicate[next(reversed(duplicate))] = "Different text"
    outline_payload[field].append(duplicate)
    with pytest.raises(ValidationError, match="duplicate"):
        validate(outline_payload)


@pytest.mark.parametrize("field", ["locations", "story_beats"])
def test_nonempty_required_inventories(outline_payload: dict, field: str) -> None:
    outline_payload[field] = []
    with pytest.raises(ValidationError):
        validate(outline_payload)


@pytest.mark.parametrize(
    ("collection", "field", "value"),
    [
        ("characters", "character_id", "../operator"),
        ("characters", "appearance", "   "),
        ("characters", "wardrobe", "x" * 241),
        ("locations", "description", "x" * 501),
        ("locations", "atmosphere", "line\x00"),
        ("story_beats", "phase", "unknown"),
        ("story_beats", "summary", "x" * 501),
        ("story_beats", "unexpected", True),
    ],
)
def test_reject_invalid_inventory_fields(
    outline_payload: dict, collection: str, field: str, value: object
) -> None:
    outline_payload[collection][0][field] = value
    with pytest.raises(ValidationError):
        validate(outline_payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [("language", "tr"), ("logline", "x" * 301), ("synopsis", "x" * 1201)],
)
def test_reject_invalid_outline_fields(outline_payload: dict, field: str, value: str) -> None:
    outline_payload[field] = value
    with pytest.raises(ValidationError):
        validate(outline_payload)


def test_inventory_limit(outline_payload: dict) -> None:
    template = outline_payload["locations"][0]
    outline_payload["locations"] = [dict(template, location_id=f"loc-{i}") for i in range(8)]
    assert len(validate(outline_payload).locations) == 8
    outline_payload["locations"].append(dict(template, location_id="loc-8"))
    with pytest.raises(ValidationError):
        validate(outline_payload)


def test_story_outline_schema_fixtures(outline_payload: dict) -> None:
    contracts = Path(__file__).resolve().parents[3] / "specs/002-storyboard-engine/contracts"
    common = json.loads((contracts / "common.schema.json").read_text(encoding="utf-8-sig"))
    schema = json.loads((contracts / "story-outline.schema.json").read_text(encoding="utf-8-sig"))
    registry = Registry().with_resource(common["$id"], Resource.from_contents(common))
    validator = Draft202012Validator(schema, registry=registry)

    persisted = validate(outline_payload).model_dump(mode="json")
    assert validator.is_valid(persisted)
    persisted["locations"] = []
    assert not validator.is_valid(persisted)
    with pytest.raises(ValidationError):
        validate(persisted)
