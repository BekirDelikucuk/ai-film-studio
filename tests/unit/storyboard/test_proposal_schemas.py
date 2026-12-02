"""Check generated proposal schemas with a local Draft 2020-12 validator."""

import json
from importlib import import_module
from importlib.resources import files
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import CreativeValidationError


def schema(stage: StageKind, **counts):
    module = import_module("ai_film_studio.storyboard.prompts.proposal_schemas")
    result = module.build_proposal_schema(stage, **counts)
    Draft202012Validator.check_schema(result)
    assert "$id" not in result
    return Draft202012Validator(result)


def test_visual_schema_requires_exact_count_and_omits_authoritative_fields() -> None:
    validator = schema(StageKind.VISUAL_ENRICHMENT, group_count=2)
    entry = {"composition": "Wide shot", "visual_prompt": "a" * 42, "camera_motion": "static"}
    assert validator.is_valid({"results": [entry, entry]})
    assert not validator.is_valid({"results": [entry]})
    assert not validator.is_valid({"results": [entry, {**entry, "shot_id": "shot-002"}]})


def test_scene_allocation_uses_actual_inventory_ranges_and_shot_count() -> None:
    validator = schema(
        StageKind.SCENE_ALLOCATION, beat_count=2, location_count=1, character_count=0, shot_count=1
    )
    item = {
        "beat_indices": [0, 1],
        "location_index": 0,
        "character_indices": [],
        "scene_purpose": "Begin the story.",
    }
    assert validator.is_valid({"scenes": [item]})
    for change in ({"beat_indices": [2]}, {"location_index": 1}, {"character_indices": [0]}):
        assert not validator.is_valid({"scenes": [{**item, **change}]})
    assert not validator.is_valid({"scenes": [item, item]})


@pytest.mark.parametrize("character_count", [0, 2])
def test_screenplay_restricts_dialogue_and_preserves_narration(character_count: int) -> None:
    validator = schema(StageKind.SCREENPLAY_GROUP, group_count=1, character_count=character_count)

    def result(kind: str, speaker: int | None, source: str) -> dict:
        return {
            "scenes": [
                {
                    "action": "A light turns on.",
                    "emotional_state": "",
                    "speech": [
                        {"kind": kind, "speaker_index": speaker, "source": source, "text": "Hello."}
                    ],
                }
            ]
        }

    assert validator.is_valid(result("narration", None, "voiceover"))
    assert validator.is_valid(result("dialogue", 0, "radio_voice")) == bool(character_count)
    assert not validator.is_valid(result("dialogue", character_count, "radio_voice"))


def test_rejects_invalid_schema_parameters() -> None:
    with pytest.raises(CreativeValidationError):
        schema(StageKind.VISUAL_ENRICHMENT, group_count=True)
    with pytest.raises(CreativeValidationError):
        schema(StageKind.SCREENPLAY_GROUP, group_count=3, character_count=2)


@pytest.mark.parametrize("stage", ["outline", "scene-allocation", "screenplay", "visual"])
def test_bundled_templates_match_approved_schemas(stage: str) -> None:
    filename = f"provider-{stage}.schema.json"
    directory = Path(__file__).resolve().parents[3] / "specs/002-storyboard-engine/contracts"
    expected = json.loads((directory / filename).read_text(encoding="utf-8-sig"))
    for metadata in ("$schema", "$id", "title"):
        del expected[metadata]
    bundled = files("ai_film_studio.storyboard.prompts").joinpath(filename)
    assert json.loads(bundled.read_text("utf-8")) == expected


def test_allocation_schema_allows_consecutive_groups_without_duplicates() -> None:
    validator = schema(
        StageKind.SCENE_ALLOCATION, beat_count=4, location_count=1, character_count=0, shot_count=2
    )
    entry = {"location_index": 0, "character_indices": [], "scene_purpose": "Reveal the key."}
    assert validator.is_valid(
        {"scenes": [{**entry, "beat_indices": [0, 1]}, {**entry, "beat_indices": [2, 3]}]}
    )
    for indices in ([0, 2], [2, 1], [0, 0], [3, 4], []):
        assert not validator.is_valid({"scenes": [{**entry, "beat_indices": indices}]})
