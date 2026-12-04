"""Verify upstream identities and prepare an immutable renderer storyboard."""

import os
import wave
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.image_provider.domain.models import Identifier, ImageBindingManifest
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.speech_provider.domain.models import SpeechClip, SpeechManifest
from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore
from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage


def renderer_shot(shot_id: str, duration: int, motion: str, image: str, audio: str | None) -> Shot:
    return Shot.model_validate(
        {
            "shot_id": shot_id,
            "duration_frames": duration,
            "camera_motion": motion,
            "image_path": image,
            "audio_path": audio,
        }
    )


def _verify_images(
    images: ImageBindingManifest,
    store: CandidateStore,
) -> None:
    for binding in images.shots:
        candidate = store.read(binding.candidate_id)
        approval = store.read_approval(binding.approval_id)
        expected = (
            images.revision_id,
            images.content_sha256,
            binding.shot_id,
            binding.candidate_id,
            binding.image_sha256,
        )
        for record in (candidate, approval):
            if (
                record.revision_id,
                record.content_sha256,
                record.shot_id,
                record.candidate_id,
                record.image_sha256,
            ) != expected:
                raise ValueError("Image approval or candidate does not match the selected binding.")
        if candidate.image_path != binding.image_path:
            raise ValueError("Image binding points to a different path.")


def _mix_clips(root: ProjectStorage, clips: tuple[SpeechClip, ...]) -> bytes:
    stream = BytesIO()
    with wave.open(stream, "wb") as output:
        output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        for clip in clips:
            with wave.open(str(root.resolve(clip.path)), "rb") as source:
                output.writeframesraw(source.readframes(clip.samples))
    return stream.getvalue()


def _verified_bytes(storage: ProjectStorage, path: str, digest: str, limit: int) -> bytes:
    with storage.resolve(path).open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit or sha256(data).hexdigest() != digest:
        raise ValueError("Approved asset bytes changed during episode preparation.")
    return data


def preparation_identity(
    images: ImageBindingManifest, speech: SpeechManifest, approved_speech: dict[str, str]
) -> str:
    return content_sha256(
        {
            "assembly_version": "1.0",
            "asset_layout": "renderer-project-relative",
            "images": images.model_dump(mode="json"),
            "speech": speech.model_dump(mode="json"),
            "approved_speech": approved_speech,
        }
    )


def prepare_episode(root: Path, image_export: str, speech_job: str, approvals_path: str) -> Path:
    """Verify inputs and publish preparation. Caller holds the project lock."""
    identifier = TypeAdapter(Identifier)
    identifier.validate_python(image_export, strict=True)
    identifier.validate_python(speech_job, strict=True)
    storage = ProjectStorage(root)
    images = ImageBindingManifest.model_validate(
        storage.read_json(f".images/exports/{image_export}.json")
    )
    if images.export_id != image_export:
        raise ValueError("Image export identity mismatch.")
    creative = LocalCreativeInput(root).read(images.revision_id, images.content_sha256)
    if creative.approval.approval_id != images.creative_approval_id:
        raise ValueError("Creative approval mismatch.")
    _verify_images(images, CandidateStore(root))
    clips = ClipStore(root)
    job = clips.load_job(speech_job)
    speech_path = f".speech/exports/{speech_job}/manifest.json"
    storage.read_json(speech_path)
    speech = SpeechManifest.model_validate_json(storage.read_bytes(speech_path))
    for record in (job, speech):
        if (record.job_id, record.revision_id, record.content_sha256, record.approval_id) != (
            speech_job,
            images.revision_id,
            images.content_sha256,
            images.creative_approval_id,
        ):
            raise ValueError("Speech manifest or job belongs to different creative inputs.")
    approved_speech = TypeAdapter(dict[str, str]).validate_python(
        storage.read_json(approvals_path), strict=True
    )
    approved_ids = {item.speech_id for shot in creative.storyboard.shots for item in shot.speech}
    if set(approved_speech) != approved_ids:
        raise ValueError("Explicit approval is required for every source speech item.")
    identity = preparation_identity(images, speech, approved_speech)
    prefix = f".episode/preparations/{identity}"
    shots = []
    files: dict[str, bytes] = {}
    for source, image, planned, sound in zip(
        creative.storyboard.shots, images.shots, job.shots, speech.shots, strict=True
    ):
        if (
            {source.shot_id, image.shot_id, planned.shot_id, sound.shot_id} != {source.shot_id}
            or {
                source.duration_frames,
                image.duration_frames,
                planned.duration_frames,
                sound.duration_frames,
            }
            != {source.duration_frames}
            or source.camera_motion.value != image.camera_motion
        ):
            raise ValueError("Upstream shot inventory, timing, or camera motion changed.")
        for item, request, clip in zip(source.speech, planned.requests, sound.clips, strict=True):
            if (
                request.model_dump(include=set(type(item).model_fields)) != item.model_dump()
                or request.shot_id != source.shot_id
                or clips.read(request.identity()) != clip
                or clip.audio_sha256 != approved_speech[item.speech_id]
            ):
                raise ValueError("Speech clip differs from its approved source line.")
        samples = sum(clip.samples for clip in sound.clips)
        if (
            not sound.fits
            or samples != sound.speech_samples
            or samples > source.duration_frames * 1000
        ):
            raise ValueError("Speech exceeds or conflicts with the original shot timing.")
        image_name = f"{source.shot_id}.png"
        files[f"assets/{image_name}"] = _verified_bytes(
            storage, image.image_path, image.image_sha256, 32 * 1024 * 1024
        )
        audio = None
        if len(sound.clips) == 1:
            clip = sound.clips[0]
            audio = f"{source.shot_id}.wav"
            files[f"assets/{audio}"] = _verified_bytes(
                storage, clip.path, clip.audio_sha256, clip.byte_length
            )
        elif sound.clips:
            audio = f"{source.shot_id}.wav"
            files[f"assets/{audio}"] = _mix_clips(storage, sound.clips)
        shots.append(
            renderer_shot(
                source.shot_id,
                source.duration_frames,
                image.camera_motion,
                f"assets/{image_name}",
                f"assets/{audio}" if audio is not None else None,
            )
        )
    document = Storyboard(
        schema_version="1.0",
        storyboard_id=creative.storyboard.episode_id,
        title=creative.storyboard.title,
        shots=tuple(shots),
    )
    files["storyboard.json"] = canonical_json(document)
    files["assembly.json"] = canonical_json(
        {
            "schema_version": "1.0",
            "assembly_sha256": identity,
            "revision_id": images.revision_id,
            "creative_approval_id": images.creative_approval_id,
            "content_sha256": images.content_sha256,
            "image_export_id": image_export,
            "speech_job_id": speech_job,
            "approved_speech": approved_speech,
            "storyboard_sha256": content_sha256(document),
        }
    )
    folder = storage.resolve(prefix)
    if folder.exists():
        if any(
            storage.resolve(f"{prefix}/{name}").read_bytes() != data for name, data in files.items()
        ):
            raise ValueError("Existing episode preparation differs from verified inputs.")
    else:
        folder.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder.parent, prefix=".prepare-") as staging:
            (Path(staging) / "assets").mkdir()
            for name, data in files.items():
                with (Path(staging) / name).open("xb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
            os.rename(staging, folder)
    return folder / "storyboard.json"
