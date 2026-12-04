"""Prepare bounded render inputs from a verified saved timeline."""

import shutil
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_film_studio.audio_subtitles.mix import mix
from ai_film_studio.audio_subtitles.models import render_srt
from ai_film_studio.domain.errors import DependencyError
from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    _mkdir,
)
from ai_film_studio.timeline.models import TimelineVersion
from ai_film_studio.timeline.service import TimelineService, VerifiedTimeline, file_sha256


def storyboard_for(version: TimelineVersion, verified: VerifiedTimeline) -> Storyboard:
    source_shots = {shot.shot_id: shot for shot in verified.source.shots}
    prefix = f"assets/.timeline-previews/{version.identity()}"
    return Storyboard(
        schema_version="1.0",
        storyboard_id=version.draft_id,
        title=verified.source.title,
        shots=tuple(
            Shot(
                shot_id=shot.shot_id,
                duration_frames=shot.duration_frames,
                image_path=f"{prefix}/{shot.shot_id}.png",
                audio_path=f"{prefix}/{shot.shot_id}.wav" if verified.tracks else None,
                camera_motion=source_shots[shot.shot_id].camera_motion,
            )
            for shot in version.edit.shots
        ),
    )


def prepare_preview(
    service: TimelineService, version: TimelineVersion, storyboard: Storyboard
) -> None:
    project = service.project
    path = project.resolve(f"assets/.timeline-previews/{version.identity()}")
    with ResourceCoordinator(None).project_lock(project.root):
        verified = service.verify(version)
        if storyboard_for(version, verified) != storyboard:
            raise ValueError("Preview assets differ from the submitted timeline.")
        _mkdir(path.parent)
        with TemporaryDirectory(dir=path.parent, prefix=".prepare-") as temporary:
            staging = Path(temporary)
            folder = staging / "assets"
            folder.mkdir()
            for shot, (source, digest) in zip(storyboard.shots, verified.images, strict=True):
                target = folder / f"{shot.shot_id}.png"
                shutil.copyfile(source, target)
                if file_sha256(target) != digest:
                    raise ValueError("Image asset changed during preview preparation.")
            if verified.tracks:
                ffmpeg = shutil.which("ffmpeg")
                if ffmpeg is None:
                    raise DependencyError("FFmpeg is required for preview audio.")
                inputs = []
                for index, track in enumerate(verified.tracks):
                    target = staging / f"input-{index}.wav"
                    shutil.copyfile(project.resolve(track.path), target)
                    if file_sha256(target) != track.sha256:
                        raise ValueError("Audio asset changed during preview preparation.")
                    inputs.append(target)
                mix(Path(ffmpeg), verified.tracks, inputs, version.edit.total_frames, staging)
                with wave.open(str(staging / "master.wav"), "rb") as master:
                    for shot in storyboard.shots:
                        samples = shot.duration_frames * 2000
                        pcm = master.readframes(samples)
                        if len(pcm) != samples * 4:
                            raise ValueError("Preview PCM does not match shot bounds.")
                        with wave.open(str(folder / f"{shot.shot_id}.wav"), "wb") as wav:
                            wav.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
                            wav.writeframes(pcm)
                    if master.readframes(1):
                        raise ValueError("Preview PCM exceeds timeline bounds.")
            (folder / "captions.srt").write_bytes(
                render_srt(verified.captions, verified.text).encode("utf-8")
            )
            (folder / "storyboard.json").write_bytes(canonical_json(storyboard))
            if path.exists():
                for file in folder.iterdir():
                    existing = project.resolve(
                        f"assets/.timeline-previews/{version.identity()}/{file.name}"
                    )
                    if file_sha256(file) != file_sha256(existing):
                        raise ValueError("Existing preview assets differ.")
            else:
                folder.rename(path)
