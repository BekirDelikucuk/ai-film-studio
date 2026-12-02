"""Scene allocation, deterministic shot plans, and visual enrichment contracts."""

from itertools import groupby
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, model_validator

from ai_film_studio.storyboard.domain.enums import CameraMotion, SpeechSource
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft, SpeechItem
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)

VisibleCharacters = Annotated[
    tuple[SafeIdentifier, ...], Field(max_length=8), BeforeValidator(freeze_array)
]


class AllocatedScene(StoryboardDocument):
    """An application-owned scene assignment from the story inventory."""

    scene_id: SafeIdentifier
    beat_ids: Annotated[
        tuple[SafeIdentifier, ...], Field(min_length=1, max_length=8), BeforeValidator(freeze_array)
    ]
    location_id: SafeIdentifier
    character_ids: VisibleCharacters
    scene_purpose: Prose = Field(min_length=1, max_length=240)

    @model_validator(mode="after")
    def validate_unique_references(self) -> Self:
        if len(set(self.beat_ids)) != len(self.beat_ids):
            raise ValueError("beat_ids contains duplicate references.")
        if len(set(self.character_ids)) != len(self.character_ids):
            raise ValueError("character_ids contains duplicate references.")
        return self


class SceneAllocation(StoryboardDocument):
    """The ordered collection of scenes derived from the brief and outline."""

    schema_version: Literal["1.0"]
    episode_id: SafeIdentifier
    brief_content_sha256: Sha256
    outline_content_sha256: Sha256
    scenes: Annotated[
        tuple[AllocatedScene, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(freeze_array),
    ]

    @model_validator(mode="after")
    def validate_unique_scenes(self) -> Self:
        if len({scene.scene_id for scene in self.scenes}) != len(self.scenes):
            raise ValueError("scenes contains duplicate identifiers.")
        return self


class PlannedShot(StoryboardDocument):
    """Application-owned timing, continuity references, and speech for one shot."""

    shot_id: SafeIdentifier
    scene_id: SafeIdentifier
    location_id: SafeIdentifier
    character_ids: VisibleCharacters
    duration_frames: int = Field(ge=24, le=2880)
    speech: Annotated[tuple[SpeechItem, ...], Field(max_length=8), BeforeValidator(freeze_array)]

    @model_validator(mode="after")
    def validate_visible_characters(self) -> Self:
        if len(set(self.character_ids)) != len(self.character_ids):
            raise ValueError("character_ids contains duplicate references.")
        for item in self.speech:
            if (
                item.source is SpeechSource.LIVE_CHARACTER
                and item.speaker_id not in self.character_ids
            ):
                raise ValueError(f"Live speech {item.speech_id} requires a visible speaker.")
        return self


class ShotPlan(StoryboardDocument):
    """The exact, ordered frame allocation for an episode."""

    schema_version: Literal["1.0"]
    episode_id: SafeIdentifier
    brief_content_sha256: Sha256
    screenplay_content_sha256: Sha256
    planner_version: Prose = Field(min_length=1, max_length=64)
    shots: Annotated[
        tuple[PlannedShot, ...], Field(min_length=1, max_length=24), BeforeValidator(freeze_array)
    ]
    total_duration_frames: int = Field(ge=120, le=2880)

    @model_validator(mode="after")
    def validate_plan(self) -> Self:
        if sum(shot.duration_frames for shot in self.shots) != self.total_duration_frames:
            raise ValueError("Shot duration sum must equal total_duration_frames.")
        if len({shot.shot_id for shot in self.shots}) != len(self.shots):
            raise ValueError("shots contains duplicate identifiers.")
        scene_order = self._scene_order()
        if len(set(scene_order)) != len(scene_order):
            raise ValueError("Shots for each scene must remain contiguous.")
        speech_ids = [item.speech_id for shot in self.shots for item in shot.speech]
        if len(set(speech_ids)) != len(speech_ids):
            raise ValueError("shots contains duplicate speech identifiers.")
        return self

    def _scene_order(self) -> tuple[str, ...]:
        return tuple(scene_id for scene_id, _ in groupby(shot.scene_id for shot in self.shots))

    def validate_references(self, brief: EpisodeBrief, screenplay: ScreenplayDraft) -> None:
        """Verify the plan's coverage, timing, and scene inventory references."""
        if self.episode_id != brief.episode_id or self.episode_id != screenplay.episode_id:
            raise CreativeValidationError(
                "Shot plan, brief, and screenplay episode IDs must match."
            )
        if len(self.shots) != brief.target_shot_count:
            raise CreativeValidationError("Shot count must match the brief.")
        if self.total_duration_frames != brief.target_duration_frames:
            raise CreativeValidationError("Total duration must match the brief.")
        if self._scene_order() != tuple(scene.scene_id for scene in screenplay.scenes):
            raise CreativeValidationError("Shot plan must cover all screenplay scenes in order.")
        scenes = {scene.scene_id: scene for scene in screenplay.scenes}
        for shot in self.shots:
            scene = scenes[shot.scene_id]
            if shot.location_id != scene.location_id:
                raise CreativeValidationError(f"Shot {shot.shot_id} location must match its scene.")
            if not set(scene.character_ids).issuperset(shot.character_ids):
                raise CreativeValidationError(
                    f"Shot {shot.shot_id} references a character outside its scene."
                )


def _parse_camera_motion(value: object) -> object:
    return CameraMotion(value) if isinstance(value, str) else value


class VisualEnrichment(StoryboardDocument):
    """The generated composition and motion for a planned shot."""

    shot_id: SafeIdentifier
    composition: Prose = Field(min_length=1, max_length=240)
    visual_prompt: Prose = Field(min_length=40, max_length=1200)
    camera_motion: Annotated[CameraMotion, BeforeValidator(_parse_camera_motion)]
