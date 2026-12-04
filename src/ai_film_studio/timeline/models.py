"""Frame-exact editorial drafts and their immutable versions."""

from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, model_validator

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.validation import (
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)


class TimelineShot(StoryboardDocument):
    shot_id: SafeIdentifier
    duration_frames: int = Field(ge=1, le=2880)
    image_approval_id: SafeIdentifier


class AudioPlacement(StoryboardDocument):
    approval_id: SafeIdentifier
    shot_id: SafeIdentifier | None = None
    start_frame: int = Field(ge=0, le=2879)
    gain_db: float = Field(default=0.0, ge=-60, le=12, allow_inf_nan=False)


class TimelineEdit(StoryboardDocument):
    shots: Annotated[
        tuple[TimelineShot, ...], Field(min_length=1, max_length=24), BeforeValidator(freeze_array)
    ]
    audio: Annotated[
        tuple[AudioPlacement, ...], Field(max_length=32), BeforeValidator(freeze_array)
    ] = ()

    @model_validator(mode="after")
    def validate_layout(self) -> Self:
        shot_ids = {shot.shot_id for shot in self.shots}
        if len(shot_ids) != len(self.shots):
            raise ValueError("Timeline shots must be unique.")
        if len({clip.approval_id for clip in self.audio}) != len(self.audio):
            raise ValueError("Audio placements must be unique.")
        if any(clip.shot_id is not None and clip.shot_id not in shot_ids for clip in self.audio):
            raise ValueError("Audio placement references an unknown shot.")
        if self.total_frames > 2880:
            raise ValueError("Timeline exceeds 2,880 frames.")
        return self

    @property
    def total_frames(self) -> int:
        return sum(shot.duration_frames for shot in self.shots)

    def starts(self) -> dict[str, int]:
        starts = {}
        position = 0
        for shot in self.shots:
            starts[shot.shot_id] = position
            position += shot.duration_frames
        return starts


class TimelineVersion(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    draft_id: SafeIdentifier
    source_revision_id: SafeIdentifier
    source_sha256: Sha256
    parent_sha256: Sha256 | None = None
    edit: TimelineEdit

    def identity(self) -> str:
        return content_sha256(self)


class TimelineCreate(StoryboardDocument):
    source_revision_id: SafeIdentifier
    source_sha256: Sha256
    image_export_id: SafeIdentifier
    audio_plan_sha256: Sha256 | None = None


class TimelineSave(StoryboardDocument):
    base_sha256: Sha256
    edit: TimelineEdit


class TimelineAudioOption(StoryboardDocument):
    approval_id: SafeIdentifier
    shot_id: SafeIdentifier | None
    role: str
    duration_frames: int = Field(gt=0)


class TimelineView(StoryboardDocument):
    version: TimelineVersion
    version_sha256: Sha256
    starts: dict[SafeIdentifier, int]
    total_frames: int

    @classmethod
    def build(cls, version: TimelineVersion) -> "TimelineView":
        return cls(
            version=version,
            version_sha256=version.identity(),
            starts=version.edit.starts(),
            total_frames=version.edit.total_frames,
        )
