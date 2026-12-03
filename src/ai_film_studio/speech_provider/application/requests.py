"""Build the ordered, revision-bound speech synthesis requests."""

from collections.abc import Set
from dataclasses import dataclass

from ai_film_studio.speech_provider.domain.models import (
    SpeechInputError,
    SpeechRequest,
    VoiceAssignments,
)
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeShot


@dataclass(frozen=True)
class ApprovedSpeechSource:
    revision_id: str
    content_sha256: str
    approval_id: str
    shots: tuple[CreativeShot, ...]


def build_requests(
    source: ApprovedSpeechSource,
    assignments: VoiceAssignments,
    available_voices: Set[str],
    runtime_profile_sha256: str,
) -> tuple[SpeechRequest, ...]:
    requests = []
    for shot in source.shots:
        for item in shot.speech:
            voice = (
                assignments.narrator
                if item.speaker_id is None
                else assignments.characters.get(item.speaker_id)
            )
            if voice is None or voice not in available_voices:
                raise SpeechInputError(f"Missing or unverified voice for speech {item.speech_id}.")
            requests.append(
                SpeechRequest(
                    **item.model_dump(),
                    revision_id=source.revision_id,
                    content_sha256=source.content_sha256,
                    approval_id=source.approval_id,
                    shot_id=shot.shot_id,
                    shot_duration_frames=shot.duration_frames,
                    voice_id=voice,
                    runtime_profile_sha256=runtime_profile_sha256,
                )
            )
    return tuple(requests)
