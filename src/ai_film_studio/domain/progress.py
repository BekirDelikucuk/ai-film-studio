"""Typed immutable render progress events."""

from enum import StrEnum
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ai_film_studio.domain.enums import RenderStatus


class ProgressKind(StrEnum):
    """Supported orchestration progress notifications."""

    STATE_CHANGED = "state_changed"
    SHOT_STARTED = "shot_started"
    SHOT_REUSED = "shot_reused"
    SHOT_RENDERED = "shot_rendered"
    OUTPUT_PUBLISHED = "output_published"
    WARNING = "warning"


class RenderProgress(BaseModel):
    """Describe verified rendering progress at an event boundary."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
    )

    job_id: str
    status: RenderStatus
    kind: ProgressKind

    total_shots: int = Field(gt=0)
    total_frames: int = Field(gt=0)

    completed_shots: int = Field(default=0, ge=0)
    completed_frames: int = Field(default=0, ge=0)

    cache_hits: int = Field(default=0, ge=0)
    rendered_shots: int = Field(default=0, ge=0)

    shot_id: str | None = None
    message: str | None = None

    @field_validator("job_id")
    @classmethod
    def validate_job_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Progress job identifier must not be blank.")

        return value

    @field_validator("shot_id", "message")
    @classmethod
    def validate_optional_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Progress text must not be blank.")

        return value

    @model_validator(mode="after")
    def validate_progress(self) -> Self:
        if self.completed_shots > self.total_shots:
            raise ValueError("Completed shots exceed total shots.")

        if self.completed_frames > self.total_frames:
            raise ValueError("Completed frames exceed total frames.")

        if self.total_frames < self.total_shots:
            raise ValueError("Total frames cannot be smaller than total shots.")

        if self.completed_frames < self.completed_shots:
            raise ValueError("Completed frames cannot be smaller than completed shots.")

        if self.completed_shots == 0 and self.completed_frames != 0:
            raise ValueError("Frames require completed shots.")

        if self.cache_hits + self.rendered_shots != self.completed_shots:
            raise ValueError("Progress counters do not match completed shots.")

        if (self.completed_shots == self.total_shots) != (
            self.completed_frames == self.total_frames
        ):
            raise ValueError("Shot and frame completion must agree.")

        if (
            self.status
            in (
                RenderStatus.PENDING,
                RenderStatus.VALIDATING,
            )
            and self.completed_shots
        ):
            raise ValueError("Early lifecycle states cannot contain completed shots.")

        if (
            self.status
            in (
                RenderStatus.COMPOSING,
                RenderStatus.VERIFYING,
                RenderStatus.COMPLETED,
            )
            and self.completed_shots != self.total_shots
        ):
            raise ValueError("Late lifecycle states require all shots.")

        shot_events = (
            ProgressKind.SHOT_STARTED,
            ProgressKind.SHOT_REUSED,
            ProgressKind.SHOT_RENDERED,
        )

        if self.kind in shot_events:
            if self.status != RenderStatus.RENDERING:
                raise ValueError("Shot events require rendering state.")

            if self.shot_id is None:
                raise ValueError("Shot events require a shot identifier.")

        if self.kind == ProgressKind.SHOT_STARTED and self.completed_shots == self.total_shots:
            raise ValueError("Cannot start a shot after all shots complete.")

        if self.kind == ProgressKind.SHOT_REUSED and self.cache_hits == 0:
            raise ValueError("Reused shot requires a recorded cache hit.")

        if self.kind == ProgressKind.SHOT_RENDERED and self.rendered_shots == 0:
            raise ValueError("Rendered shot requires a recorded render.")

        if self.kind == ProgressKind.OUTPUT_PUBLISHED and self.status not in (
            RenderStatus.VERIFYING,
            RenderStatus.COMPLETED,
        ):
            raise ValueError("Output publication requires a final lifecycle state.")

        if self.kind == ProgressKind.WARNING and self.message is None:
            raise ValueError("Warning events require a message.")

        return self

    @property
    def shot_completion_percent(self) -> float:
        return self.completed_shots / self.total_shots * 100

    @property
    def frame_completion_percent(self) -> float:
        return self.completed_frames / self.total_frames * 100

    @property
    def is_completed(self) -> bool:
        return self.status == RenderStatus.COMPLETED
