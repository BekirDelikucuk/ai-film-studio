"""Speech request and voice assignment contracts."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.screenplay import SpeechItem
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256, StoryboardDocument

VoiceId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]
RevisionId = Annotated[str, StringConstraints(pattern=r"^rev-[a-f0-9]{32}$")]


class SpeechInputError(ValueError):
    """An approved source or voice assignment is unsuitable for synthesis."""


class VoiceAssignments(StoryboardDocument):
    narrator: VoiceId | None = None
    characters: dict[SafeIdentifier, VoiceId]


class RuntimeConfig(StoryboardDocument):
    python: str
    assets: str
    digests: dict[str, Sha256]
    voices: dict[VoiceId, str]
    packages: dict[str, str] = Field(min_length=1, max_length=256)


class SpeechRequest(SpeechItem):
    schema_version: Literal["1.0"] = "1.0"
    revision_id: RevisionId
    content_sha256: Sha256
    approval_id: SafeIdentifier
    shot_id: SafeIdentifier
    shot_duration_frames: int = Field(ge=24, le=2880)
    voice_id: VoiceId
    runtime_profile_sha256: Sha256

    def identity(self) -> str:
        return content_sha256(self)


class ShotSpeech(StoryboardDocument):
    shot_id: SafeIdentifier
    duration_frames: int = Field(ge=24, le=2880)
    requests: tuple[SpeechRequest, ...]


class SpeechJob(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    job_id: SafeIdentifier
    revision_id: RevisionId
    content_sha256: Sha256
    approval_id: SafeIdentifier
    runtime_profile_sha256: Sha256
    assignments: VoiceAssignments
    shots: tuple[ShotSpeech, ...]


class SpeechClip(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    request_sha256: Sha256
    audio_sha256: Sha256
    path: str
    byte_length: int = Field(gt=0, le=15 * 1024 * 1024)
    samples: int = Field(gt=0, le=24_000 * 300)
    synthesis_seconds: float | None = Field(default=None, ge=0)


class ShotSpeechResult(StoryboardDocument):
    shot_id: SafeIdentifier
    duration_frames: int
    clips: tuple[SpeechClip, ...]
    speech_samples: int
    fits: bool


class SpeechManifest(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    job_id: SafeIdentifier
    revision_id: RevisionId
    content_sha256: Sha256
    approval_id: SafeIdentifier
    shots: tuple[ShotSpeechResult, ...]
