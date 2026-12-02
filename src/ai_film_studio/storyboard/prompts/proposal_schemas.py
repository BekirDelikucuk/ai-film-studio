"""Build compact, self-contained schemas for local generation requests."""

import json
from importlib.resources import files
from typing import Any, cast

from pydantic import JsonValue

from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import CreativeValidationError

_TEMPLATES = {
    StageKind.STORY_OUTLINE: "provider-outline.schema.json",
    StageKind.SCENE_ALLOCATION: "provider-scene-allocation.schema.json",
    StageKind.SCREENPLAY_GROUP: "provider-screenplay.schema.json",
    StageKind.VISUAL_ENRICHMENT: "provider-visual.schema.json",
}


def _count(value: int | None, minimum: int, maximum: int, name: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise CreativeValidationError(f"{name} must be an integer from {minimum} to {maximum}.")
    return value


def build_proposal_schema(
    stage: StageKind,
    *,
    group_count: int | None = None,
    beat_count: int | None = None,
    location_count: int | None = None,
    character_count: int | None = None,
    shot_count: int | None = None,
) -> dict[str, JsonValue]:
    """Restrict a fresh schema to the requested group and current inventory."""
    try:
        template = _TEMPLATES[stage]
    except KeyError as exc:
        raise CreativeValidationError(f"No proposal schema is registered for {stage}.") from exc
    schema: dict[str, Any] = json.loads(files(__package__).joinpath(template).read_text("utf-8"))
    if stage == StageKind.SCENE_ALLOCATION:
        scenes = schema["properties"]["scenes"]
        scenes["maxItems"] = _count(shot_count, 1, 24, "shot_count")
        properties = scenes["items"]["properties"]
        beats = _count(beat_count, 1, 8, "beat_count")
        # Ordered coverage and unique per-scene indices imply a consecutive slice.
        properties["beat_indices"] = {
            "type": "array",
            "enum": [
                list(range(start, start + count))
                for count in range(1, beats + 1)
                for start in range(beats - count + 1)
            ],
        }
        properties["location_index"]["maximum"] = _count(location_count, 1, 8, "location_count") - 1
        characters = _count(character_count, 0, 8, "character_count")
        indices = properties["character_indices"]
        indices["maxItems"] = characters
        if characters:
            indices["items"]["maximum"] = characters - 1
        else:
            indices["items"] = False

    if stage in {StageKind.SCREENPLAY_GROUP, StageKind.VISUAL_ENRICHMENT}:
        count = _count(group_count, 1, 2, "group_count")
        key = "scenes" if stage == StageKind.SCREENPLAY_GROUP else "results"
        items = schema["properties"][key]
        items["minItems"] = items["maxItems"] = count
        if stage == StageKind.SCREENPLAY_GROUP:
            characters = _count(character_count, 0, 8, "character_count")
            speech = items["items"]["properties"]["speech"]["items"]
            speaker = speech["properties"]["speaker_index"]
            dialogue = speech["allOf"][0]["else"]["properties"]
            if characters:
                speaker["anyOf"][0]["maximum"] = characters - 1
                dialogue["speaker_index"]["maximum"] = characters - 1
            else:
                speech["properties"]["speaker_index"] = {"type": "null"}
                dialogue["speaker_index"] = False
    return cast(dict[str, JsonValue], schema)
