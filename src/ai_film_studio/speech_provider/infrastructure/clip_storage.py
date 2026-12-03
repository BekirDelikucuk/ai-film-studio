"""Validate and publish immutable speech clips under the project lock."""

import os
import wave
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from ai_film_studio.speech_provider.domain.models import SpeechClip, SpeechJob, SpeechManifest
from ai_film_studio.speech_provider.infrastructure.kokoro_runtime import MAX_WAV_BYTES
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

_digest = TypeAdapter(Sha256)


def _samples(data: bytes) -> int:
    if not 0 < len(data) <= MAX_WAV_BYTES:
        raise ValueError("WAV exceeds the supported size.")
    try:
        with wave.open(BytesIO(data), "rb") as audio:
            params = (audio.getnchannels(), audio.getsampwidth(), audio.getframerate())
            if params != (1, 2, 24000):
                raise ValueError("Expected a mono PCM16 WAV at 24 kHz.")
            frames = audio.getnframes()
            if not 0 < frames <= 24_000 * 300:
                raise ValueError("Invalid speech sample count.")
            if len(audio.readframes(frames)) != frames * 2:
                raise ValueError("Speech WAV is truncated.")
            return frames
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid speech WAV.") from exc


class ClipStore:
    def __init__(self, root: Path) -> None:
        self.storage = ProjectStorage(root)

    def _prefix(self, identity: str) -> str:
        return f".speech/clips/{_digest.validate_python(identity, strict=True)}"

    def _read(self, reference: str, limit: int) -> bytes:
        path = self.storage.resolve(reference)
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Unsafe speech asset.")
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Speech asset exceeds supported size.")
        return data

    def read(self, identity: str) -> SpeechClip | None:
        prefix = self._prefix(identity)
        if not self.storage.resolve(prefix).exists():
            return None
        record = SpeechClip.model_validate(
            decode_json(self._read(f"{prefix}/clip.json", 8192), max_bytes=8192)
        )
        audio_path = f"{prefix}/speech.wav"
        if record.request_sha256 != identity or record.path != audio_path:
            raise ValueError("Speech asset identity mismatch.")
        data = self._read(audio_path, MAX_WAV_BYTES)
        if len(data) != record.byte_length or sha256(data).hexdigest() != record.audio_sha256:
            raise ValueError("Speech audio digest or size mismatch.")
        if _samples(data) != record.samples:
            raise ValueError("Speech sample count mismatch.")
        return record

    def publish(
        self, identity: str, data: bytes, *, synthesis_seconds: float | None = None
    ) -> SpeechClip:
        prefix = self._prefix(identity)
        record = SpeechClip(
            request_sha256=identity,
            audio_sha256=sha256(data).hexdigest(),
            path=f"{prefix}/speech.wav",
            byte_length=len(data),
            samples=_samples(data),
            synthesis_seconds=synthesis_seconds,
        )
        existing = self.read(identity)
        if existing is not None:
            if existing != record.model_copy(
                update={"synthesis_seconds": existing.synthesis_seconds}
            ):
                raise ValueError("A different speech asset already exists for the request.")
            return existing
        self._publish_directory(prefix, {"speech.wav": data, "clip.json": canonical_json(record)})
        return record

    def _publish_directory(self, prefix: str, files: dict[str, bytes]) -> None:
        destination = self.storage.resolve(prefix)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent, prefix=".publish-") as staging:
            folder = Path(staging)
            for name, payload in files.items():
                with (folder / name).open("xb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            os.rename(folder, destination)

    def save_job(self, job: SpeechJob) -> None:
        self._publish_directory(f".speech/jobs/{job.job_id}", {"job.json": canonical_json(job)})

    def load_job(self, job_id: str) -> SpeechJob:
        job_id = TypeAdapter(SafeIdentifier).validate_python(job_id, strict=True)
        data = self._read(f".speech/jobs/{job_id}/job.json", 1024 * 1024)
        decode_json(data, max_bytes=1024 * 1024)
        job = SpeechJob.model_validate_json(data)
        if job.job_id != job_id:
            raise ValueError("Speech job identity mismatch.")
        return job

    def publish_manifest(self, manifest: SpeechManifest) -> None:
        prefix = f".speech/exports/{manifest.job_id}"
        payload = canonical_json(manifest.model_dump(exclude_none=True))
        if self.storage.resolve(prefix).exists():
            if self._read(f"{prefix}/manifest.json", 1024 * 1024) != payload:
                raise ValueError("Existing speech manifest differs.")
            return
        self._publish_directory(prefix, {"manifest.json": payload})
