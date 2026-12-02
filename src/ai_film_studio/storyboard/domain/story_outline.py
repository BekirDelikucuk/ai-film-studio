"""Validated story outlines and episode-local creative inventory."""

from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, model_validator

from ai_film_studio.storyboard.domain.enums import StoryPhase
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    StoryboardDocument,
    freeze_array,
)


class CharacterProfile(StoryboardDocument):
    """Appearance and characterization scoped to an episode."""

    character_id: SafeIdentifier
    name: Prose = Field(min_length=1, max_length=100)
    appearance: Prose = Field(min_length=1, max_length=500)
    wardrobe: Prose = Field(max_length=240)
    personality: Prose = Field(max_length=240)
    motivation: Prose = Field(max_length=300)


class LocationProfile(StoryboardDocument):
    """A creative environment used by the outline."""

    location_id: SafeIdentifier
    name: Prose = Field(min_length=1, max_length=100)
    description: Prose = Field(min_length=1, max_length=500)
    visual_details: Prose = Field(max_length=500)
    lighting: Prose = Field(max_length=240)
    atmosphere: Prose = Field(max_length=240)


def _parse_phase(value: object) -> object:
    if isinstance(value, str):
        return StoryPhase(value)
    return value


class StoryBeat(StoryboardDocument):
    """An ordered narrative event."""

    beat_id: SafeIdentifier
    phase: Annotated[StoryPhase, BeforeValidator(_parse_phase)]
    summary: Prose = Field(min_length=1, max_length=500)


class StoryOutline(StoryboardDocument):
    """The episode narrative with unique inventory and beat identities."""

    schema_version: Literal["1.0"]
    episode_id: SafeIdentifier
    title: Prose = Field(min_length=1, max_length=160)
    language: Literal["en"]
    logline: Prose = Field(min_length=1, max_length=300)
    synopsis: Prose = Field(min_length=1, max_length=1200)
    characters: Annotated[
        tuple[CharacterProfile, ...], Field(max_length=8), BeforeValidator(freeze_array)
    ]
    locations: Annotated[
        tuple[LocationProfile, ...],
        Field(min_length=1, max_length=8),
        BeforeValidator(freeze_array),
    ]
    story_beats: Annotated[
        tuple[StoryBeat, ...], Field(min_length=1, max_length=8), BeforeValidator(freeze_array)
    ]

    @model_validator(mode="after")
    def validate_unique_identifiers(self) -> Self:
        for name, identifiers in (
            ("characters", [item.character_id for item in self.characters]),
            ("locations", [item.location_id for item in self.locations]),
            ("story_beats", [item.beat_id for item in self.story_beats]),
        ):
            if len(set(identifiers)) != len(identifiers):
                raise ValueError(f"{name} contains duplicate identifiers.")
        return self
