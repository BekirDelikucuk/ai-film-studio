"""Verify exact local segment joins with independently generated media."""

import shutil
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest

from ai_film_studio.long_episode import service
from ai_film_studio.long_episode.models import EpisodePlan, Segment, SegmentSlot


def test_interrupted_join_reuses_staged_segments_and_verifies_exact_timing(tmp_path, monkeypatch):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg and FFprobe required")
    clips = []
    for index, color in enumerate(("blue", "green"), start=1):
        path = tmp_path / f"segment-{index}.mp4"
        subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=1920x1080:r=24:d=5",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={index * 400}:sample_rate=48000:d=5",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-threads:v",
                "2",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ac",
                "2",
                str(path),
            ],
            check=True,
            timeout=60,
        )
        clips.append(
            Segment(
                segment_id=f"segment-{index}",
                frames=120,
                revision_id=f"rev-{index}",
                content_sha256=f"{index}" * 64,
                approval_id=f"approval-{index}",
                path=path.name,
                sha256=sha256(path.read_bytes()).hexdigest(),
            )
        )
    plan = EpisodePlan(
        episode_id="test",
        title="Fixture",
        target_frames=240,
        slots=tuple(SegmentSlot(segment_id=clip.segment_id, frames=clip.frames) for clip in clips),
    )
    monkeypatch.setattr(service, "_verify_segment_approval", lambda *_: None)

    def interrupt(*_args):
        raise RuntimeError("join interrupted")

    args = (tmp_path, plan, clips, Path(ffmpeg), Path(ffprobe))
    with monkeypatch.context() as trial:
        trial.setattr(service, "join", interrupt)
        with pytest.raises(RuntimeError, match="join interrupted"):
            service.assemble_episode(*args)
    staged = sorted(tmp_path.glob(".long-episodes/*/segments/*/clip.mp4"))
    assert len(staged) == 2
    times = [path.stat().st_mtime_ns for path in staged]
    output = service.assemble_episode(*args)
    assert [path.stat().st_mtime_ns for path in staged] == times
    assert service.assemble_episode(*args) == output
    assert service.verify_video(Path(ffprobe), output, 240)["audio_samples"] == 480000
    with staged[0].open("ab") as handle:
        handle.write(b"tampered checkpoint")
    with pytest.raises(ValueError, match="Staged segment digest mismatch"):
        service.assemble_episode(*args)
