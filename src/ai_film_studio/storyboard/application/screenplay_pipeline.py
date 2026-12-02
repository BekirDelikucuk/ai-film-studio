"""Generate ordered screenplay groups and construct the authoritative timed plan."""

from dataclasses import dataclass
from functools import partial
from typing import Annotated

from pydantic import BeforeValidator, Field, JsonValue

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages, ProviderStages
from ai_film_studio.storyboard.application.request_partitioning import (
    PartitionItem,
    partition_requests,
)
from ai_film_studio.storyboard.application.shot_planner import build_shot_plan
from ai_film_studio.storyboard.application.speech_placement import place_speech
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft, ScreenplayScene
from ai_film_studio.storyboard.domain.shot_plan import AllocatedScene, ShotPlan
from ai_film_studio.storyboard.domain.validation import StoryboardDocument, freeze_array


class ScreenplayGroup(StoryboardDocument):
    """An ordered group of validated screenplay scenes."""

    scenes: Annotated[
        tuple[ScreenplayScene, ...],
        Field(min_length=1, max_length=2),
        BeforeValidator(freeze_array),
    ]


@dataclass(frozen=True, slots=True)
class ScreenplayStages:
    screenplay: ScreenplayDraft
    plan: ShotPlan


def _map_group(
    data: object, expected: tuple[AllocatedScene, ...], characters: tuple[str, ...]
) -> ScreenplayGroup:
    if not isinstance(data, dict) or data.keys() != {"scenes"}:
        raise CreativeValidationError("Screenplay group must contain only scenes.")
    entries = data["scenes"]
    if not isinstance(entries, list) or len(entries) != len(expected):
        raise CreativeValidationError("Screenplay response must match the requested scene count.")
    scenes: list[ScreenplayScene] = []
    for raw, authoritative in zip(entries, expected, strict=True):
        if not isinstance(raw, dict) or raw.keys() != {"action", "emotional_state", "speech"}:
            raise CreativeValidationError("Screenplay proposal cannot change scene metadata.")
        raw_speech = raw["speech"]
        if not isinstance(raw_speech, list) or len(raw_speech) > 8:
            raise CreativeValidationError(
                "Each scene must contain an array of at most eight lines."
            )
        speech: list[dict[str, object]] = []
        for i, line in enumerate(raw_speech, 1):
            if not isinstance(line, dict) or line.keys() != {
                "kind",
                "speaker_index",
                "source",
                "text",
            }:
                raise CreativeValidationError("Speech proposal contains unexpected fields.")
            index = line["speaker_index"]
            speaker = None
            if index is not None:
                if type(index) is not int or not 0 <= index < len(characters):
                    raise CreativeValidationError(
                        "Speech speaker index is outside the character inventory."
                    )
                speaker = characters[index]
            if line["source"] == "live_character" and speaker not in authoritative.character_ids:
                raise CreativeValidationError(
                    "Live speech requires a character visible in its scene."
                )
            speech.append(
                {
                    "speech_id": f"speech-{authoritative.scene_id}-{i:03d}",
                    "speaker_id": speaker,
                    "kind": line["kind"],
                    "source": line["source"],
                    "text": line["text"],
                }
            )
        scenes.append(
            ScreenplayScene.model_validate(
                {
                    **authoritative.model_dump(exclude={"scene_purpose"}),
                    "action": raw["action"],
                    "emotional_state": raw["emotional_state"],
                    "speech": speech,
                }
            )
        )
    return ScreenplayGroup(scenes=tuple(scenes))


def _scene_inputs(source: OutlineStages) -> tuple[PartitionItem, ...]:
    brief, outline, allocation = source.brief, source.outline, source.allocation
    scenes = allocation.scenes
    by_location = {location.location_id: location for location in outline.locations}
    by_beat = {beat.beat_id: beat for beat in outline.story_beats}
    by_character = {character.character_id: character for character in outline.characters}
    shots_per_scene, extra_shots = divmod(brief.target_shot_count, len(scenes))
    base_frames, extra_frames = divmod(brief.target_duration_frames, brief.target_shot_count)
    offset = 0
    result = []
    for i, scene in enumerate(scenes):
        shot_count = shots_per_scene + (i < extra_shots)
        word_capacity = sum(
            (base_frames + (index < extra_frames)) // 12
            for index in range(offset, offset + shot_count)
        )
        offset += shot_count
        item_source: dict[str, JsonValue] = {
            "scene_purpose": scene.scene_purpose,
            "word_capacity": word_capacity,
            "location": by_location[scene.location_id].model_dump(mode="json"),
            "story_beats": [by_beat[beat].model_dump(mode="json") for beat in scene.beat_ids],
            "visible_characters": [
                by_character[character].model_dump(mode="json") for character in scene.character_ids
            ],
        }
        result.append(PartitionItem(scene.scene_id, scene.scene_id, item_source))
    return tuple(result)


async def generate_screenplay_and_plan(
    source: OutlineStages, stages: ProviderStages, *, safety_margin: int = 512
) -> ScreenplayStages:
    """Generate scenes against fixed allocations, then plan and place every spoken line."""
    brief, outline, allocation = source.brief, source.outline, source.allocation
    stage = StageKind.SCREENPLAY_GROUP
    items = _scene_inputs(source)
    item_by_id = {item.item_id: item.source for item in items}
    scene_by_id = {scene.scene_id: scene for scene in allocation.scenes}
    shared: dict[str, JsonValue] = {
        "synopsis": outline.synopsis,
        "tone": brief.tone,
        "constraints": list(brief.creative_constraints),
        "character_inventory": [
            {"name": character.name, "character_id": character.character_id}
            for character in outline.characters
        ],
    }
    groups = partition_requests(
        stage,
        items,
        shared,
        stages.options_for(stage),
        character_count=len(outline.characters),
        safety_margin=safety_margin,
    )
    characters = tuple(character.character_id for character in outline.characters)
    dependencies = (content_sha256(brief), content_sha256(outline), content_sha256(allocation))
    scenes: list[ScreenplayScene] = []
    for group in groups:
        expected = tuple(scene_by_id[identity] for identity in group.item_ids)
        group_source: dict[str, JsonValue] = {
            **shared,
            "scenes": [item_by_id[identity] for identity in group.item_ids],
        }
        result = await stages.generate(
            stage,
            partial(_map_group, expected=expected, characters=characters),
            model_type=ScreenplayGroup,
            source=group_source,
            schema=group.schema,
            dependencies=dependencies,
            partition_ids=group.item_ids,
            stage_id=f"screenplay-{group.item_ids[0]}",
        )
        if tuple(
            (scene.scene_id, scene.beat_ids, scene.location_id, scene.character_ids)
            for scene in result.scenes
        ) != tuple(
            (scene.scene_id, scene.beat_ids, scene.location_id, scene.character_ids)
            for scene in expected
        ):
            raise CreativeValidationError(
                "Accepted screenplay group does not match its allocation."
            )
        scenes.extend(result.scenes)
    screenplay = ScreenplayDraft(
        schema_version="1.0",
        episode_id=brief.episode_id,
        language=brief.language,
        outline_content_sha256=dependencies[1],
        scenes=tuple(scenes),
    )
    screenplay.validate_references(brief, outline)
    plan = build_shot_plan(
        brief,
        screenplay,
        brief_content_sha256=dependencies[0],
        screenplay_content_sha256=content_sha256(screenplay),
    )
    return ScreenplayStages(screenplay, place_speech(plan, screenplay))
