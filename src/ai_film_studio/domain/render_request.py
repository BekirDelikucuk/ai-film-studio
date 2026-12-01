"""Immutable application render requests and successful results."""

import math
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.models import (
    OutputProfile,
    Storyboard,
)
from ai_film_studio.domain.render_job import RenderJob


class RenderRequest(BaseModel):
    """Describe one local film rendering attempt."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
    )

    storyboard: Storyboard
    output_path: str

    profile: OutputProfile = Field(default_factory=OutputProfile)

    overwrite: bool = False
    use_cache: bool = True
    previous_job_id: str | None = None

    @field_validator("storyboard")
    @classmethod
    def validate_storyboard(cls, value: Storyboard) -> Storyboard:
        return Storyboard.model_validate(value.model_dump())

    @field_validator("profile")
    @classmethod
    def validate_profile(cls, value: OutputProfile) -> OutputProfile:
        return OutputProfile.model_validate(value.model_dump())

    @field_validator("output_path")
    @classmethod
    def validate_output_path(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Output path must not be blank.")

        return value

    @field_validator("previous_job_id")
    @classmethod
    def validate_previous_job_id(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Previous job identifier must not be blank.")

        return value

    @property
    def total_frames(self) -> int:
        return self.storyboard.total_frames

    @property
    def total_shots(self) -> int:
        return self.storyboard.shot_count


class RenderResult(BaseModel):
    """Represent successfully published and persisted output."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
    )

    job: RenderJob
    output_path: str

    total_shots: int = Field(gt=0)
    total_frames: int = Field(gt=0)

    cache_hits: int = Field(ge=0)
    rendered_shots: int = Field(ge=0)

    elapsed_seconds: float = Field(
        ge=0,
        allow_inf_nan=False,
    )

    @field_validator(
        "elapsed_seconds",
        mode="before",
    )
    @classmethod
    def validate_elapsed(cls, value: object) -> object:
        if type(value) not in (int, float):
            raise ValueError("Elapsed time must be numeric.")

        if not isinstance(value, (int, float)):
            raise ValueError("Invalid elapsed time.")

        try:
            finite = math.isfinite(value)
        except OverflowError as exc:
            raise ValueError("Elapsed time exceeds supported range.") from exc

        if not finite or value < 0:
            raise ValueError("Elapsed time must be finite and non-negative.")

        return value

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        if self.job.status != RenderStatus.COMPLETED:
            raise ValueError("Render result requires a completed job.")

        if self.output_path != self.job.output_path:
            raise ValueError("Published output must match the job destination.")

        if self.total_shots != self.job.completed_shot_count:
            raise ValueError("Completed shot count does not match result.")

        if self.total_frames != self.job.completed_frame_count:
            raise ValueError("Completed frame count does not match result.")

        if self.cache_hits + self.rendered_shots != self.total_shots:
            raise ValueError("Cache and rendered shot counts must cover all shots.")

        return self

    @property
    def cache_hit_ratio(self) -> float:
        return self.cache_hits / self.total_shots

    @property
    def media_duration_seconds(self) -> float:
        return self.total_frames / 24
