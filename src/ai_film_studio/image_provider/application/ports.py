"""Verified creative input boundary."""

from dataclasses import dataclass
from typing import Protocol

from ai_film_studio.storyboard.domain.creative_storyboard import (
    ApprovalRecord,
    CreativeStoryboard,
)


@dataclass(frozen=True)
class VerifiedCreative:
    storyboard: CreativeStoryboard
    approval: ApprovalRecord


class CreativeInput(Protocol):
    def read(self, revision_id: str, expected_content_sha256: str) -> VerifiedCreative: ...
