"""Build an editor package from verified Feature 005 and Feature 007 artifacts."""

import csv
from io import StringIO
from pathlib import Path

from pydantic import TypeAdapter

from ai_film_studio.audio_subtitles.service import inspect
from ai_film_studio.domain.models import Storyboard
from ai_film_studio.editor_export.package import Asset, publish_package
from ai_film_studio.episode_orchestrator.prepare import prepare_episode
from ai_film_studio.image_provider.domain.models import RelativePath
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256, StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage


class ExportRequest(StoryboardDocument):
    image_export_id: SafeIdentifier
    speech_job_id: SafeIdentifier
    speech_approvals: RelativePath
    audio_plan_sha256: Sha256
    reference_video: RelativePath
    reference_video_sha256: Sha256


def export_episode(root: Path, name: str, request: ExportRequest) -> Path:
    """Verify assembly inputs and export to a named folder with no editor dependency."""
    name = TypeAdapter(SafeIdentifier).validate_python(name, strict=True)
    store = ProjectStorage(root)
    storyboard_path = prepare_episode(
        root, request.image_export_id, request.speech_job_id, request.speech_approvals
    )
    prepared = ProjectStorage(storyboard_path.parent)
    document = Storyboard.model_validate_json(prepared.read_bytes("storyboard.json"))
    assembly = prepared.read_json("assembly.json")
    audio = inspect(root, request.audio_plan_sha256)
    if not isinstance(assembly, dict) or not isinstance(audio, dict):
        raise ValueError("Assembly or audio evidence is invalid.")
    plan = audio.get("plan")
    if not isinstance(plan, dict) or (
        plan.get("revision_id"),
        plan.get("content_sha256"),
        plan.get("speech_job_id"),
        plan.get("duration_frames"),
    ) != (
        assembly.get("revision_id"),
        assembly.get("content_sha256"),
        request.speech_job_id,
        document.total_frames,
    ):
        raise ValueError("Audio artifacts belong to different episode inputs.")
    asset_prefix = f".audio-subtitles/{request.audio_plan_sha256}"
    assets = [
        Asset(
            store.resolve(request.reference_video),
            "media/reference.mp4",
            request.reference_video_sha256,
        ),
        Asset(
            store.resolve(f"{asset_prefix}/master.wav"),
            "media/master.wav",
            str(audio["master_sha256"]),
        ),
        Asset(
            store.resolve(f"{asset_prefix}/subtitles.srt"),
            "media/subtitles.en.srt",
            str(audio["srt_sha256"]),
        ),
    ]
    from ai_film_studio.image_provider.domain.models import ImageBindingManifest

    binding = ImageBindingManifest.model_validate(
        store.read_json(f".images/exports/{request.image_export_id}.json")
    )
    shots = []
    start = 0
    for shot, image in zip(document.shots, binding.shots, strict=True):
        still = f"media/{shot.shot_id}.png"
        assets.append(Asset(prepared.resolve(shot.image_path), still, image.image_sha256))
        end = start + shot.duration_frames
        shots.append(
            {
                "shot_id": shot.shot_id,
                "start_frame": start,
                "end_frame": end,
                "duration_frames": shot.duration_frames,
                "camera_motion": shot.camera_motion.value,
                "image": still,
                "candidate_id": image.candidate_id,
                "approval_id": image.approval_id,
            }
        )
        start = end
    destination = store.resolve(f".editor-exports/{name}")
    timeline = StringIO(newline="")
    fields = ["shot_id", "start_frame", "end_frame", "duration_frames", "camera_motion", "image"]
    writer = csv.DictWriter(timeline, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(shots)
    publish_package(
        destination,
        assets,
        {
            "title": document.title,
            "duration_frames": start,
            "frame_rate": 24,
            "width": 1920,
            "height": 1080,
            "shots": shots,
            "assembly": assembly,
            "audio_plan_sha256": request.audio_plan_sha256,
            "audio_master": "media/master.wav",
            "subtitles": "media/subtitles.en.srt",
            "reference_video": "media/reference.mp4",
        },
        timeline_csv=timeline.getvalue().encode("utf-8"),
    )
    return destination
