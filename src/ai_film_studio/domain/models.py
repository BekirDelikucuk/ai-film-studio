"""Typed domain models for AI Film Studio."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ai_film_studio.domain.enums import CameraMotion

EncoderPreset = Literal[
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
]


class OutputProfile(BaseModel):
    """Normalized final MP4 output configuration."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
    )

    width: Literal[1920] = 1920
    height: Literal[1080] = 1080
    fps: Literal[24] = 24

    container: Literal["mp4"] = "mp4"
    video_codec: Literal["h264"] = "h264"
    video_encoder: Literal["libx264"] = "libx264"
    pixel_format: Literal["yuv420p"] = "yuv420p"

    audio_codec: Literal["aac"] = "aac"
    audio_sample_rate: Literal[48000] = 48000
    audio_channels: Literal[2] = 2

    crf: int = Field(default=20, ge=0, le=51)
    preset: EncoderPreset = "fast"


class Shot(BaseModel):
    """A single shot within a storyboard."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
    )

    shot_id: str
    image_path: str
    audio_path: str | None = None
    duration_frames: int = Field(gt=0)
    camera_motion: CameraMotion = CameraMotion.STATIC

    @field_validator("shot_id", "image_path")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        """Reject empty identifiers and image paths."""
        if not value.strip():
            raise ValueError("Identifier or path cannot be empty.")
        return value

    @field_validator("audio_path")
    @classmethod
    def validate_audio_path(cls, value: str | None) -> str | None:
        """Allow missing audio but reject empty paths."""
        if value is not None and not value.strip():
            raise ValueError("Audio path cannot be empty.")
        return value

    @field_validator("camera_motion", mode="before")
    @classmethod
    def validate_camera_motion(cls, value: object) -> CameraMotion:
        """Convert valid strings to CameraMotion."""
        if isinstance(value, CameraMotion):
            return value

        if isinstance(value, str):
            return CameraMotion(value)

        raise ValueError("Camera motion must be a valid string.")

    @property
    def frame_count(self) -> int:
        """Return the authoritative frame count."""
        return self.duration_frames

    @property
    def duration_seconds(self) -> float:
        """Return the derived duration at 24 FPS."""
        return self.duration_frames / 24

    @property
    def has_audio(self) -> bool:
        """Return whether an audio path is provided."""
        return self.audio_path is not None


class Storyboard(BaseModel):
    """An ordered collection of shots for a video production."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
    )

    schema_version: Literal["1.0"]
    storyboard_id: str
    title: str
    shots: tuple[Shot, ...] = Field(min_length=1)

    @field_validator("storyboard_id", "title")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        """Reject empty identifiers and titles."""
        if not value.strip():
            raise ValueError("Storyboard ID or title cannot be empty.")
        return value

    @field_validator("shots", mode="before")
    @classmethod
    def normalize_shots(cls, value: object) -> object:
        """Convert incoming JSON-style lists into immutable tuples."""
        if isinstance(value, list):
            return tuple(value)
        return value

    @field_validator("shots")
    @classmethod
    def validate_unique_shot_ids(cls, value: tuple[Shot, ...]) -> tuple[Shot, ...]:
        """Reject duplicate shot identifiers."""
        seen: set[str] = set()

        for shot in value:
            if shot.shot_id in seen:
                raise ValueError(f"Duplicate shot ID: {shot.shot_id}")
            seen.add(shot.shot_id)

        return value

    @property
    def shot_count(self) -> int:
        """Return the number of shots."""
        return len(self.shots)

    @property
    def total_frames(self) -> int:
        """Return the authoritative total frame count."""
        return sum(shot.frame_count for shot in self.shots)

    @property
    def total_duration_seconds(self) -> float:
        """Return the total derived duration at 24 FPS."""
        return self.total_frames / 24
