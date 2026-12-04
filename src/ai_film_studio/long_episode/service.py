"""Stage approved segments and publish a verified full-length episode."""

import os
import shutil
from collections.abc import Sequence
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.long_episode.media import join, verify_decode, verify_video
from ai_film_studio.long_episode.models import EpisodePlan, Segment
from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage


def _sha256(path: Path) -> str:
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Expected a regular local video file.")
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def _verify_segment_approval(root: Path, segment: Segment) -> None:
    creative = LocalCreativeInput(root).read(segment.revision_id, segment.content_sha256)
    if (
        creative.approval.approval_id != segment.approval_id
        or creative.storyboard.total_duration_frames != segment.frames
    ):
        raise ValueError("Segment does not match its approved creative identity and timing.")


def stage_segment(root: Path, plan: EpisodePlan, segment: Segment, ffprobe: Path) -> Path:
    """Stage once, then verify and reuse the immutable checkpoint."""
    slot = next((slot for slot in plan.slots if slot.segment_id == segment.segment_id), None)
    if slot is None or slot.frames != segment.frames:
        raise ValueError("Segment is outside the approved scaffold.")
    _verify_segment_approval(root, segment)
    store = ProjectStorage(root)
    identity = content_sha256(plan)
    prefix = f".long-episodes/{identity}/segments/{segment.segment_id}"
    destination = store.resolve(prefix)
    receipt = canonical_json(segment)
    source = store.resolve(segment.path)
    if _sha256(source) != segment.sha256:
        raise ValueError("Segment input digest mismatch.")
    if destination.exists():
        if store.read_bytes(f"{prefix}/receipt.json") != receipt:
            raise ValueError("Conflicting segment already staged. Use a different episode plan.")
        staged = store.resolve(f"{prefix}/clip.mp4")
        if _sha256(staged) != segment.sha256:
            raise ValueError("Staged segment digest mismatch.")
        return staged
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".stage-") as temporary:
        folder = Path(temporary)
        staged = folder / "clip.mp4"
        shutil.copyfile(source, staged)
        if _sha256(staged) != segment.sha256:
            raise ValueError("Segment changed during staging.")
        verify_video(ffprobe, staged, segment.frames)
        (folder / "receipt.json").write_bytes(receipt)
        os.rename(folder, destination)
    return destination / "clip.mp4"


def assemble_episode(
    root: Path, plan: EpisodePlan, segments: Sequence[Segment], ffmpeg: Path, ffprobe: Path
) -> Path:
    """Compose all approved segments under the caller's project lock."""
    started = monotonic()
    ordered = plan.ordered(segments)
    staged = tuple(stage_segment(root, plan, segment, ffprobe) for segment in ordered)
    store = ProjectStorage(root)
    prefix = f".long-episodes/{content_sha256(plan)}/published"
    destination = store.resolve(prefix)
    if destination.exists():
        evidence = store.read_json(f"{prefix}/manifest.json")
        path = store.resolve(f"{prefix}/episode.mp4")
        if (
            not isinstance(evidence, dict)
            or evidence.get("segments_sha256") != content_sha256(ordered)
            or _sha256(path) != evidence.get("video_sha256")
        ):
            raise ValueError("Published long episode differs from the verified assembly.")
        return path
    with TemporaryDirectory(dir=destination.parent, prefix=".join-") as temporary:
        folder = Path(temporary)
        video = folder / "episode.mp4"
        join(ffmpeg, staged, tuple(segment.frames for segment in ordered), video)
        metadata = verify_video(ffprobe, video, plan.target_frames)
        verify_decode(ffmpeg, video)
        (folder / "manifest.json").write_bytes(
            canonical_json(
                {
                    "schema_version": "1.0",
                    "plan_sha256": content_sha256(plan),
                    "segments_sha256": content_sha256(ordered),
                    "segments": [segment.model_dump(mode="json") for segment in ordered],
                    "video_sha256": _sha256(video),
                    "video_bytes": video.stat().st_size,
                    "complete_decode": True,
                    "media": metadata,
                    "assembly_seconds": round(monotonic() - started, 3),
                }
            )
        )
        os.rename(folder, destination)
    return destination / "episode.mp4"
