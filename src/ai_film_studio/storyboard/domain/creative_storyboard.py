"""Creative storyboard content and immutable revision and approval records."""

import re
import unicodedata
from datetime import UTC, datetime
from itertools import groupby
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from ai_film_studio.storyboard.domain.enums import RevisionOrigin
from ai_film_studio.storyboard.domain.screenplay import ScreenplayScene, SpeechItem
from ai_film_studio.storyboard.domain.shot_plan import PlannedShot, VisualEnrichment
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile, LocationProfile
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)


def visual_prompt_key(text: str) -> str:
    """Normalize for comparison while preserving the stored creative text."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


class CreativeShot(PlannedShot, VisualEnrichment):
    """A planned shot with its composition, prompt, and camera motion."""


class CreativeStoryboard(StoryboardDocument):
    """Self-contained creative content without renderer assets or approval metadata."""

    schema_version: Literal["1.0"]
    episode_id: SafeIdentifier
    title: Prose = Field(min_length=1, max_length=160)
    language: Literal["en"]
    fps: int = Field(ge=24, le=24)
    total_duration_frames: int = Field(ge=120, le=2880)
    outline_content_sha256: Sha256
    screenplay_content_sha256: Sha256
    shot_plan_content_sha256: Sha256
    characters: Annotated[
        tuple[CharacterProfile, ...], Field(max_length=8), BeforeValidator(freeze_array)
    ]
    locations: Annotated[
        tuple[LocationProfile, ...],
        Field(min_length=1, max_length=8),
        BeforeValidator(freeze_array),
    ]
    scenes: Annotated[
        tuple[ScreenplayScene, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(freeze_array),
    ]
    shots: Annotated[
        tuple[CreativeShot, ...], Field(min_length=1, max_length=24), BeforeValidator(freeze_array)
    ]

    @model_validator(mode="after")
    def validate_relationships(self) -> Self:
        character_ids = {item.character_id for item in self.characters}
        location_ids = {item.location_id for item in self.locations}
        for name, identifiers, count in (
            ("characters", character_ids, len(self.characters)),
            ("locations", location_ids, len(self.locations)),
            ("scenes", {item.scene_id for item in self.scenes}, len(self.scenes)),
            ("shots", {item.shot_id for item in self.shots}, len(self.shots)),
        ):
            if len(identifiers) != count:
                raise ValueError(f"{name} contains duplicate identifiers.")
        if sum(shot.duration_frames for shot in self.shots) != self.total_duration_frames:
            raise ValueError("Shot duration sum must equal total_duration_frames.")

        scene_order = tuple(
            scene_id for scene_id, _ in groupby(shot.scene_id for shot in self.shots)
        )
        if scene_order != tuple(scene.scene_id for scene in self.scenes):
            raise ValueError("Shots must cover all scenes in order.")
        scenes = {scene.scene_id: scene for scene in self.scenes}
        screenplay_speech: list[SpeechItem] = []
        for scene in self.scenes:
            if scene.location_id not in location_ids:
                raise ValueError(f"Scene {scene.scene_id} references an unknown location.")
            if not character_ids.issuperset(scene.character_ids):
                raise ValueError(f"Scene {scene.scene_id} references an unknown character.")
            for item in scene.speech:
                if item.speaker_id is not None and item.speaker_id not in character_ids:
                    raise ValueError(f"Speech {item.speech_id} references an unknown speaker.")
            screenplay_speech.extend(scene.speech)
        if len({item.speech_id for item in screenplay_speech}) != len(screenplay_speech):
            raise ValueError("Scenes contain duplicate speech identifiers.")

        prompts: set[str] = set()
        for shot in self.shots:
            scene = scenes[shot.scene_id]
            if shot.location_id != scene.location_id:
                raise ValueError(f"Shot {shot.shot_id} location must match its scene.")
            if not set(scene.character_ids).issuperset(shot.character_ids):
                raise ValueError(f"Shot {shot.shot_id} includes a character outside its scene.")
            prompt_key = visual_prompt_key(shot.visual_prompt)
            if prompt_key in prompts:
                raise ValueError(f"Shot {shot.shot_id} contains a duplicate visual prompt.")
            prompts.add(prompt_key)
        for scene_id, shots in groupby(self.shots, key=lambda shot: shot.scene_id):
            if tuple(item for shot in shots for item in shot.speech) != scenes[scene_id].speech:
                raise ValueError(f"Shot speech must match screenplay speech for scene {scene_id}.")
        return self


def _parse_origin(value: object) -> object:
    return RevisionOrigin(value) if isinstance(value, str) else value


def _normalize_utc(value: object) -> datetime:
    if isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})",
        value,
    ):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Timestamp must be a timezone-aware date-time.")
    return value.astimezone(UTC)


def _check_reference(value: object) -> object:
    if isinstance(value, str):
        if not re.fullmatch(r"(?:\.storyboard/)?[a-z0-9][a-z0-9._/-]*", value) or any(
            part in {"", ".", ".."} for part in value.split("/")
        ):
            raise ValueError("Reference must be a relative document path without traversal.")
    return value


UtcTimestamp = Annotated[datetime, BeforeValidator(_normalize_utc)]
DocumentReference = Annotated[
    str, StringConstraints(min_length=1, max_length=512), BeforeValidator(_check_reference)
]
RevisionId = Annotated[
    str, StringConstraints(min_length=36, max_length=36, pattern=r"^rev-[a-f0-9]{32}$")
]


class CreativeRevision(StoryboardDocument):
    """Immutable metadata for one published version of creative content."""

    schema_version: Literal["1.0"]
    revision_id: RevisionId
    episode_id: SafeIdentifier
    parent_revision_id: RevisionId | None
    content_sha256: Sha256
    source_manifest_sha256: Sha256
    content_reference: DocumentReference
    provenance_references: Annotated[
        tuple[DocumentReference, ...], Field(max_length=256), BeforeValidator(freeze_array)
    ]
    origin: Annotated[RevisionOrigin, BeforeValidator(_parse_origin)]
    created_at: UtcTimestamp

    @model_validator(mode="after")
    def validate_revision(self) -> Self:
        if len(set(self.provenance_references)) != len(self.provenance_references):
            raise ValueError("provenance_references contains duplicate paths.")
        if self.parent_revision_id == self.revision_id:
            raise ValueError("A revision cannot be its own parent.")
        return self


class ApprovalRecord(StoryboardDocument):
    """Explicit human approval bound to one exact revision and content hash."""

    schema_version: Literal["1.0"]
    approval_id: SafeIdentifier
    episode_id: SafeIdentifier
    revision_id: SafeIdentifier
    content_sha256: Sha256
    approved_at: UtcTimestamp
    approval_method: Literal["explicit_user_confirmation"]
    reviewer_note: Prose = Field(max_length=1000)
