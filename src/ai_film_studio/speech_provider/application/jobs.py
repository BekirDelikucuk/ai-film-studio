"""Create and resume ordered speech jobs under the caller's project lock."""

from collections.abc import Set
from time import monotonic
from typing import Protocol

from ai_film_studio.speech_provider.application.requests import ApprovedSpeechSource, build_requests
from ai_film_studio.speech_provider.domain.models import (
    ShotSpeech,
    ShotSpeechResult,
    SpeechClip,
    SpeechJob,
    SpeechManifest,
    VoiceAssignments,
)


class SpeechRuntime(Protocol):
    def identity(self) -> str: ...
    def synthesize(self, text: str, voice_id: str) -> bytes: ...


class SpeechStore(Protocol):
    def read(self, identity: str) -> SpeechClip | None: ...
    def publish(
        self, identity: str, data: bytes, *, synthesis_seconds: float | None = None
    ) -> SpeechClip: ...
    def publish_manifest(self, manifest: SpeechManifest) -> None: ...


def create_job(
    job_id: str,
    source: ApprovedSpeechSource,
    assignments: VoiceAssignments,
    available_voices: Set[str],
    runtime_profile_sha256: str,
) -> SpeechJob:
    requests = build_requests(source, assignments, available_voices, runtime_profile_sha256)
    return SpeechJob(
        job_id=job_id,
        revision_id=source.revision_id,
        content_sha256=source.content_sha256,
        approval_id=source.approval_id,
        runtime_profile_sha256=runtime_profile_sha256,
        assignments=assignments,
        shots=tuple(
            ShotSpeech(
                shot_id=shot.shot_id,
                duration_frames=shot.duration_frames,
                requests=tuple(request for request in requests if request.shot_id == shot.shot_id),
            )
            for shot in source.shots
        ),
    )


def run_job(job: SpeechJob, store: SpeechStore, runtime: SpeechRuntime) -> SpeechManifest:
    if job.runtime_profile_sha256 != runtime.identity():
        raise ValueError("Speech runtime identity differs from the saved job.")
    verified = {
        request.identity(): store.read(request.identity())
        for shot in job.shots
        for request in shot.requests
    }
    shots = []
    for shot in job.shots:
        clips = []
        for request in shot.requests:
            identity = request.identity()
            clip = verified[identity]
            if clip is None:
                started = monotonic()
                audio = runtime.synthesize(request.text, request.voice_id)
                clip = store.publish(identity, audio, synthesis_seconds=monotonic() - started)
                verified[identity] = clip
            clips.append(clip)
        samples = sum(clip.samples for clip in clips)
        shots.append(
            ShotSpeechResult(
                shot_id=shot.shot_id,
                duration_frames=shot.duration_frames,
                clips=tuple(clips),
                speech_samples=samples,
                fits=samples <= shot.duration_frames * 1000,
            )
        )
    manifest = SpeechManifest(
        job_id=job.job_id,
        revision_id=job.revision_id,
        content_sha256=job.content_sha256,
        approval_id=job.approval_id,
        shots=tuple(shots),
    )
    store.publish_manifest(manifest)
    return manifest
