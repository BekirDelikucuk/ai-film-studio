"""Verify approved plans and publish synchronized local audio artifacts."""

import os
import shutil
import wave
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_film_studio.audio_subtitles.mix import mix
from ai_film_studio.audio_subtitles.models import AssetApproval, AudioPlan, render_srt
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore
from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import archive_shared_payload

_MAX_INPUT = 64 * 1024**2


def load_plan(store: ProjectStorage, reference: str) -> AudioPlan:
    store.read_json(reference)
    return AudioPlan.model_validate_json(store.read_bytes(reference))


def _verified_inputs(store: ProjectStorage, plan: AudioPlan) -> tuple[list[Path], dict[str, str]]:
    source = LocalCreativeInput(store.root).read(plan.revision_id, plan.content_sha256)
    if source.storyboard.total_duration_frames != plan.duration_frames:
        raise ValueError("Audio plan duration differs from the approved episode.")
    clips = ClipStore(store.root)
    job = clips.load_job(plan.speech_job_id)
    if (job.revision_id, job.content_sha256, job.approval_id) != (
        plan.revision_id,
        plan.content_sha256,
        source.approval.approval_id,
    ):
        raise ValueError("Speech job identity differs from the creative approval.")
    requests = {r.speech_id: r for shot in job.shots for r in shot.requests}
    source_text = {item.speech_id: item for shot in source.storyboard.shots for item in shot.speech}
    speech_tracks = {track.speech_id: track for track in plan.tracks if track.speech_id}
    if set(speech_tracks) != set(source_text):
        raise ValueError("The plan must select all approved speech lines.")
    for cue in plan.captions:
        track = speech_tracks[cue.speech_id]
        if cue.start_frame < track.start_frame or cue.end_frame > track.end_frame:
            raise ValueError("Caption cue lies outside its speech track window.")
    paths = []
    for track in plan.tracks:
        approval = AssetApproval.model_validate(
            store.read_json(f".audio-approvals/{track.approval_id}.json")
        )
        if approval != AssetApproval(
            approval_id=track.approval_id,
            content_sha256=plan.content_sha256,
            path=track.path,
            sha256=track.sha256,
            role=track.role,
            speech_id=track.speech_id,
        ):
            raise ValueError("Audio source lacks matching explicit approval.")
        if track.speech_id is not None:
            request = requests.get(track.speech_id)
            item = source_text[track.speech_id]
            if (
                request is None
                or request.model_dump(include=set(type(item).model_fields)) != item.model_dump()
            ):
                raise ValueError("Speech track text or source differs from the approved revision.")
            clip = clips.read(request.identity())
            if (
                clip is None
                or (clip.path, clip.audio_sha256) != (track.path, track.sha256)
                or track.role != item.kind.value
            ):
                raise ValueError("The selected speech track does not match its verified clip.")
        path = store.resolve(track.path)
        if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > _MAX_INPUT:
            raise ValueError("Audio track must be a bounded local regular file.")
        with path.open("rb") as handle:
            if file_digest(handle, "sha256").hexdigest() != track.sha256:
                raise ValueError("Audio source digest mismatch.")
        WaveAudioValidator().validate(path, duration_frames=track.end_frame - track.start_frame)
        paths.append(path)
    return paths, {key: item.text for key, item in source_text.items()}


def validate(root: Path, plan: AudioPlan) -> None:
    _verified_inputs(ProjectStorage(root), plan)


def publish_approval(root: Path, approval: AssetApproval) -> None:
    store = ProjectStorage(root)
    asset = store.resolve(approval.path)
    if not asset.is_file() or asset.stat().st_nlink != 1 or asset.stat().st_size > _MAX_INPUT:
        raise ValueError("Audio approval requires a bounded local regular file.")
    with asset.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != approval.sha256:
            raise ValueError("Audio approval digest mismatch.")
    reference = f".audio-approvals/{approval.approval_id}.json"
    path = store.resolve(reference)
    payload = canonical_json(approval)
    if path.exists():
        if store.read_bytes(reference) != payload:
            raise ValueError("Conflicting audio approval already exists.")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    archive_shared_payload(path.parent, path.name, payload)


def assemble(root: Path, plan: AudioPlan, ffmpeg: Path) -> Path:
    """Verify inputs and publish a complete output directory under the project lock."""
    store = ProjectStorage(root)
    paths, texts = _verified_inputs(store, plan)
    identity = content_sha256(plan)
    prefix = f".audio-subtitles/{identity}"
    destination = store.resolve(prefix)
    if destination.exists():
        inspect(root, identity)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".mix-") as directory:
        workspace = Path(directory)
        with TemporaryDirectory() as inputs:
            staged = []
            for index, (path, track) in enumerate(zip(paths, plan.tracks, strict=True)):
                target = Path(inputs) / f"clip-{index}.wav"
                shutil.copyfile(path, target)
                with target.open("rb") as handle:
                    if file_digest(handle, "sha256").hexdigest() != track.sha256:
                        raise ValueError("Audio source changed during staging.")
                staged.append(target)
            peak = mix(ffmpeg, plan.tracks, staged, plan.duration_frames, workspace)
        subtitles = render_srt(plan.captions, texts).encode("utf-8")
        (workspace / "subtitles.srt").write_bytes(subtitles)
        master = workspace / "master.wav"
        with master.open("rb") as handle:
            audio_digest = file_digest(handle, "sha256").hexdigest()
        (workspace / "manifest.json").write_bytes(
            canonical_json(
                {
                    "schema_version": "1.0",
                    "plan_sha256": identity,
                    "plan": plan.model_dump(mode="json"),
                    "master_sha256": audio_digest,
                    "srt_sha256": sha256(subtitles).hexdigest(),
                    "peak_linear": peak,
                    "sample_rate": 48000,
                    "channels": 2,
                    "pcm_bits": 16,
                    "samples_per_channel": plan.duration_frames * 2000,
                }
            )
        )
        os.rename(workspace, destination)
    return destination


def inspect(root: Path, identity: str) -> object:
    from pydantic import TypeAdapter

    from ai_film_studio.storyboard.domain.validation import Sha256

    key = TypeAdapter(Sha256).validate_python(identity, strict=True)
    store = ProjectStorage(root)
    prefix = f".audio-subtitles/{key}"
    evidence = store.read_json(f"{prefix}/manifest.json")
    if not isinstance(evidence, dict) or evidence.get("plan_sha256") != key:
        raise ValueError("Audio output identity mismatch.")
    if content_sha256(evidence.get("plan")) != key:
        raise ValueError("Audio plan digest mismatch.")
    plan = AudioPlan.model_validate_json(canonical_json(evidence.get("plan")))
    for filename, field in (
        ("master.wav", "master_sha256"),
        ("subtitles.srt", "srt_sha256"),
    ):
        path = store.resolve(f"{prefix}/{filename}")
        with path.open("rb") as handle:
            if file_digest(handle, "sha256").hexdigest() != evidence.get(field):
                raise ValueError("Audio or subtitle output digest mismatch.")
    with wave.open(str(store.resolve(f"{prefix}/master.wav")), "rb") as audio:
        if (
            audio.getnchannels(),
            audio.getsampwidth(),
            audio.getframerate(),
            audio.getnframes(),
        ) != (2, 2, 48000, plan.duration_frames * 2000):
            raise ValueError("Published audio profile or duration mismatch.")
    return evidence
