"""Strict plans and deterministic SRT serialization."""

from collections.abc import Mapping, Sequence
from typing import Literal, Self

from pydantic import Field, model_validator

from ai_film_studio.image_provider.domain.models import RelativePath
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256, StoryboardDocument


class FrameRange(StoryboardDocument):
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.end_frame <= self.start_frame:
            raise ValueError("A timeline range must end after it starts.")
        return self


class AudioTrack(FrameRange):
    role: Literal["dialogue", "narration", "music", "ambience", "effect"]
    path: RelativePath
    sha256: Sha256
    approval_id: SafeIdentifier
    speech_id: SafeIdentifier | None = None
    gain_db: float = Field(default=0, ge=-60, le=12, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_role(self) -> Self:
        if (self.role in {"dialogue", "narration"}) != (self.speech_id is not None):
            raise ValueError("Only dialogue and narration require a speech ID.")
        return self


class Caption(FrameRange):
    speech_id: SafeIdentifier


class AssetApproval(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: SafeIdentifier
    content_sha256: Sha256
    path: RelativePath
    sha256: Sha256
    role: Literal["dialogue", "narration", "music", "ambience", "effect"]
    speech_id: SafeIdentifier | None = None
    method: Literal["explicit_user_confirmation"] = "explicit_user_confirmation"


class AudioPlan(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    revision_id: SafeIdentifier
    content_sha256: Sha256
    speech_job_id: SafeIdentifier
    duration_frames: int = Field(gt=0, le=28800)
    tracks: tuple[AudioTrack, ...] = Field(max_length=32)
    captions: tuple[Caption, ...] = Field(max_length=32)

    @model_validator(mode="after")
    def verify_timing(self) -> Self:
        if any(item.end_frame > self.duration_frames for item in (*self.tracks, *self.captions)):
            raise ValueError("Timeline range exceeds the episode duration.")
        previous: Caption | None = None
        for cue in self.captions:
            if previous and cue.start_frame < previous.end_frame:
                raise ValueError("Caption cues overlap or are out of order.")
            previous = cue
        spoken = [t.speech_id for t in self.tracks if t.speech_id is not None]
        captioned = [c.speech_id for c in self.captions]
        if len(set(spoken)) != len(spoken) or sorted(spoken) != sorted(captioned):
            raise ValueError("Every selected speech track requires one unique caption.")
        return self


def _timestamp(frame: int) -> str:
    seconds, millis = divmod(frame * 1000 // 24, 1000)
    minutes, second = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02d}:{minute:02d}:{second:02d},{millis:03d}"


def render_srt(cues: Sequence[Caption], text: Mapping[str, str]) -> str:
    blocks = []
    for index, cue in enumerate(cues, start=1):
        line = " ".join(text[cue.speech_id].splitlines())
        blocks.append(
            f"{index}\n{_timestamp(cue.start_frame)} --> {_timestamp(cue.end_frame)}\n{line}\n"
        )
    return "\n".join(blocks)
