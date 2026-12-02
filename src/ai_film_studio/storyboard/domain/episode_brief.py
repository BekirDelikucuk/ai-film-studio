"""The validated, versioned request for a creative episode."""

from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, model_validator

from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    StoryboardDocument,
    freeze_array,
)


class EpisodeBrief(StoryboardDocument):
    """A creative request with an exact frame budget at 24 fps."""

    schema_version: Literal["1.0"]
    episode_id: SafeIdentifier
    title: Annotated[Prose, Field(min_length=1, max_length=160)]
    premise: Annotated[Prose, Field(min_length=1, max_length=2000)]
    genre: Annotated[Prose, Field(min_length=1, max_length=80)]
    tone: Annotated[Prose, Field(min_length=1, max_length=120)]
    visual_style: Annotated[Prose, Field(min_length=1, max_length=240)] = "photorealistic cinematic"
    language: Literal["en"]
    target_duration_frames: int = Field(ge=120, le=2880)
    target_shot_count: int = Field(ge=1, le=24)
    creative_constraints: Annotated[
        tuple[
            Annotated[Prose, Field(min_length=1, max_length=240)],
            ...,
        ],
        Field(max_length=8),
        BeforeValidator(freeze_array),
    ] = ()

    @model_validator(mode="after")
    def validate_frame_capacity(self) -> Self:
        minimum_frames = 24 * self.target_shot_count
        if self.target_duration_frames < minimum_frames:
            raise ValueError(
                f"target_duration_frames must be at least {minimum_frames} "
                f"for {self.target_shot_count} shots."
            )
        return self
