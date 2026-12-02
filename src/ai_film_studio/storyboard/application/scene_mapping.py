"""Validate provider proposals and assign stable scene identities."""

from itertools import groupby
from typing import Annotated

from pydantic import BeforeValidator, Field, ValidationError, model_validator

from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.shot_plan import AllocatedScene, SceneAllocation
from ai_film_studio.storyboard.domain.story_outline import StoryOutline
from ai_film_studio.storyboard.domain.validation import Prose, StoryboardDocument, freeze_array

InventoryIndex = Annotated[int, Field(ge=0, le=7)]


class _SceneProposal(StoryboardDocument):
    beat_indices: Annotated[
        tuple[InventoryIndex, ...], Field(min_length=1, max_length=8), BeforeValidator(freeze_array)
    ]
    location_index: InventoryIndex
    character_indices: Annotated[
        tuple[InventoryIndex, ...], Field(max_length=8), BeforeValidator(freeze_array)
    ]
    scene_purpose: Prose = Field(min_length=1, max_length=240)

    @model_validator(mode="after")
    def validate_unique_indices(self) -> "_SceneProposal":
        if len(set(self.beat_indices)) != len(self.beat_indices):
            raise ValueError("beat_indices contains duplicate values.")
        if len(set(self.character_indices)) != len(self.character_indices):
            raise ValueError("character_indices contains duplicate values.")
        return self


class _AllocationProposal(StoryboardDocument):
    scenes: Annotated[
        tuple[_SceneProposal, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(freeze_array),
    ]


def map_scene_allocation(
    proposal: object,
    brief: EpisodeBrief,
    outline: StoryOutline,
    *,
    brief_content_sha256: str,
    outline_content_sha256: str,
) -> SceneAllocation:
    """Map an untrusted scene proposal against the accepted outline inventory."""
    try:
        parsed = _AllocationProposal.model_validate(proposal)
    except ValidationError as exc:
        raise CreativeValidationError("Invalid provider scene allocation structure.") from exc
    if outline.episode_id != brief.episode_id:
        raise CreativeValidationError("Outline and brief episode IDs must match.")
    if len(parsed.scenes) > brief.target_shot_count:
        raise CreativeValidationError("Scene count exceeds the requested shot count.")

    beats = tuple(beat.beat_id for beat in outline.story_beats)
    locations = tuple(location.location_id for location in outline.locations)
    characters = tuple(character.character_id for character in outline.characters)
    mapped: list[AllocatedScene] = []
    for ordinal, scene in enumerate(parsed.scenes, start=1):
        try:
            mapped.append(
                AllocatedScene(
                    scene_id=f"scene-{ordinal:03d}",
                    beat_ids=tuple(beats[index] for index in scene.beat_indices),
                    location_id=locations[scene.location_index],
                    character_ids=tuple(characters[index] for index in scene.character_indices),
                    scene_purpose=scene.scene_purpose,
                )
            )
        except IndexError as exc:
            raise CreativeValidationError(
                f"Scene proposal {ordinal} references an index outside the outline inventory."
            ) from exc

    flattened = (beat_id for scene in mapped for beat_id in scene.beat_ids)
    if tuple(beat_id for beat_id, _ in groupby(flattened)) != beats:
        raise CreativeValidationError(
            f"Cover outline beat indices 0 through {len(beats) - 1} in ascending order. "
            "Use one beat per scene when possible. Never return to an earlier index."
        )
    return SceneAllocation(
        schema_version="1.0",
        episode_id=brief.episode_id,
        brief_content_sha256=brief_content_sha256,
        outline_content_sha256=outline_content_sha256,
        scenes=tuple(mapped),
    )
