"""Screenplay documents and their episode-local speech references."""

from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, model_validator

from ai_film_studio.storyboard.domain.enums import SpeechKind, SpeechSource
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.story_outline import StoryOutline
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)


def _parse_kind(value: object) -> object:
    return SpeechKind(value) if isinstance(value, str) else value


def _parse_source(value: object) -> object:
    return SpeechSource(value) if isinstance(value, str) else value


class SpeechItem(StoryboardDocument):
    """One spoken line with explicit speaker and audio origin."""

    speech_id: SafeIdentifier
    kind: Annotated[SpeechKind, BeforeValidator(_parse_kind)]
    speaker_id: SafeIdentifier | None
    source: Annotated[SpeechSource, BeforeValidator(_parse_source)]
    text: Prose = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def validate_speaker(self) -> Self:
        if self.kind is SpeechKind.NARRATION:
            if self.speaker_id is not None or self.source is not SpeechSource.VOICEOVER:
                raise ValueError("Narration requires voiceover and a null speaker_id.")
        elif self.speaker_id is None:
            raise ValueError("Dialogue requires a speaker_id.")
        return self


class ScreenplayScene(StoryboardDocument):
    """An ordered scene with action, visible characters, and optional spoken content."""

    scene_id: SafeIdentifier
    beat_ids: Annotated[
        tuple[SafeIdentifier, ...], Field(min_length=1, max_length=8), BeforeValidator(freeze_array)
    ]
    location_id: SafeIdentifier
    character_ids: Annotated[
        tuple[SafeIdentifier, ...], Field(max_length=8), BeforeValidator(freeze_array)
    ]
    action: Prose = Field(min_length=1, max_length=800)
    emotional_state: Prose = Field(max_length=240)
    speech: Annotated[tuple[SpeechItem, ...], Field(max_length=8), BeforeValidator(freeze_array)]

    @model_validator(mode="after")
    def validate_unique_references(self) -> Self:
        if len(set(self.beat_ids)) != len(self.beat_ids):
            raise ValueError("beat_ids contains duplicate references.")
        if len(set(self.character_ids)) != len(self.character_ids):
            raise ValueError("character_ids contains duplicate references.")
        return self


class ScreenplayDraft(StoryboardDocument):
    """The versioned, scene-ordered screenplay for an episode."""

    schema_version: Literal["1.0"]
    episode_id: SafeIdentifier
    language: Literal["en"]
    outline_content_sha256: Sha256
    scenes: Annotated[
        tuple[ScreenplayScene, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(freeze_array),
    ]

    @model_validator(mode="after")
    def validate_unique_identifiers(self) -> Self:
        scene_ids = [scene.scene_id for scene in self.scenes]
        speech_ids = [item.speech_id for scene in self.scenes for item in scene.speech]
        if len(set(scene_ids)) != len(scene_ids):
            raise ValueError("scenes contains duplicate identifiers.")
        if len(set(speech_ids)) != len(speech_ids):
            raise ValueError("speech contains duplicate identifiers.")
        return self

    def validate_references(self, brief: EpisodeBrief, outline: StoryOutline) -> None:
        """Validate scene and speaker references against the originating documents."""
        if self.episode_id != brief.episode_id or self.episode_id != outline.episode_id:
            raise CreativeValidationError("Screenplay, brief, and outline episode IDs must match.")
        if len(self.scenes) > brief.target_shot_count:
            raise CreativeValidationError(
                "Screenplay scene count exceeds the requested shot count."
            )

        character_ids = {item.character_id for item in outline.characters}
        location_ids = {item.location_id for item in outline.locations}
        beat_ids = {item.beat_id for item in outline.story_beats}
        for scene in self.scenes:
            if scene.location_id not in location_ids:
                raise CreativeValidationError(
                    f"Scene {scene.scene_id} references an unknown location."
                )
            if not beat_ids.issuperset(scene.beat_ids):
                raise CreativeValidationError(f"Scene {scene.scene_id} references an unknown beat.")
            if not character_ids.issuperset(scene.character_ids):
                raise CreativeValidationError(
                    f"Scene {scene.scene_id} references an unknown character."
                )
            for item in scene.speech:
                if item.speaker_id is not None and item.speaker_id not in character_ids:
                    raise CreativeValidationError(
                        f"Speech {item.speech_id} references an unknown speaker."
                    )
