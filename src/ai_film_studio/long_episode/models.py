"""The ordered episode scaffold and segment receipts."""

from collections.abc import Sequence
from typing import Literal, Self

from pydantic import Field, model_validator

from ai_film_studio.image_provider.domain.models import RelativePath
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
)


class SegmentSlot(StoryboardDocument):
    segment_id: SafeIdentifier
    frames: int = Field(ge=120, le=2880)


class Segment(SegmentSlot):
    revision_id: SafeIdentifier
    content_sha256: Sha256
    approval_id: SafeIdentifier
    path: RelativePath
    sha256: Sha256


class EpisodePlan(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    episode_id: SafeIdentifier
    title: Prose = Field(min_length=1, max_length=160)
    target_frames: int = Field(ge=240, le=14400)
    slots: tuple[SegmentSlot, ...] = Field(min_length=2, max_length=12)

    @model_validator(mode="after")
    def validate_slots(self) -> Self:
        if len({slot.segment_id for slot in self.slots}) != len(self.slots):
            raise ValueError("Segment IDs must be unique.")
        if sum(slot.frames for slot in self.slots) != self.target_frames:
            raise ValueError("Segment frame allocations do not equal the episode target.")
        return self

    def ordered(self, segments: Sequence[Segment]) -> tuple[Segment, ...]:
        by_id = {segment.segment_id: segment for segment in segments}
        if len(by_id) != len(segments) or set(by_id) != {slot.segment_id for slot in self.slots}:
            raise ValueError("Exactly all planned segments are required.")
        ordered = tuple(by_id[slot.segment_id] for slot in self.slots)
        if len({segment.revision_id for segment in ordered}) != len(ordered):
            raise ValueError("A creative revision cannot be repeated as a separate segment.")
        if any(
            slot.frames != segment.frames for slot, segment in zip(self.slots, ordered, strict=True)
        ):
            raise ValueError("A segment does not match its approved frame allocation.")
        return ordered
