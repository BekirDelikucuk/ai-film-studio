"""Registry records and explicit episode selections."""

from typing import Literal, Self

from pydantic import model_validator

from ai_film_studio.image_provider.domain.models import ReferenceBinding, RelativePath
from ai_film_studio.speech_provider.domain.models import VoiceAssignments, VoiceId
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile, LocationProfile
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256, StoryboardDocument


class Selection(StoryboardDocument):
    registry_id: SafeIdentifier
    revision_sha256: Sha256


class SourceRevision(StoryboardDocument):
    revision_id: SafeIdentifier
    content_sha256: Sha256
    approval_id: SafeIdentifier


class ReferenceGrant(StoryboardDocument):
    binding: ReferenceBinding
    approval_path: RelativePath


class VoiceGrant(StoryboardDocument):
    voice_id: VoiceId
    runtime_sha256: Sha256


class RegistryRecord(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    registry_id: SafeIdentifier
    profile: CharacterProfile | LocationProfile
    source: SourceRevision | None = None
    reference: ReferenceGrant | None = None
    voice: VoiceGrant | None = None

    @model_validator(mode="after")
    def validate_grant_subject(self) -> Self:
        if isinstance(self.profile, LocationProfile) and (self.reference or self.voice):
            raise ValueError("Character reference and voice grants require a character profile.")
        if self.reference and isinstance(self.profile, CharacterProfile):
            if self.reference.binding.character_id != self.profile.character_id:
                raise ValueError("Reference approval belongs to a different character.")
        return self

    def identity(self) -> str:
        return content_sha256(self)


class EpisodeSelection(StoryboardDocument):
    characters: dict[SafeIdentifier, Selection]
    locations: dict[SafeIdentifier, Selection]
    voice_runtime_sha256: Sha256 | None = None


class EpisodeSnapshot(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    selection: EpisodeSelection
    characters: dict[SafeIdentifier, CharacterProfile]
    locations: dict[SafeIdentifier, LocationProfile]
    voices: VoiceAssignments
    references: dict[SafeIdentifier, ReferenceGrant]
