"""Loss-aware local joins with exact video and presentation-audio checks."""

import json
from fractions import Fraction
from pathlib import Path

from ai_film_studio.infrastructure.process_runner import ProcessRunner

SAMPLES_PER_FRAME = 2000


def verify_video(ffprobe: Path, path: Path, frames: int) -> dict[str, object]:
    result = ProcessRunner().run(
        ffprobe,
        [
            "-v",
            "error",
            "-count_frames",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        timeout=300,
    )
    streams = json.loads(result.stdout)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(streams) != 2 or len(video) != 1 or len(audio) != 1:
        raise ValueError("Expected one video and one audio stream.")
    v, a = video[0], audio[0]
    if (
        v["codec_name"],
        v["width"],
        v["height"],
        v["avg_frame_rate"],
        int(v["nb_read_frames"]),
    ) != ("h264", 1920, 1080, "24/1", frames):
        raise ValueError("Unexpected segment video profile or decoded frame count.")
    if (a["codec_name"], a["sample_rate"], a["channels"]) != ("aac", "48000", 2):
        raise ValueError("Unexpected segment audio profile.")
    duration = Fraction(frames, 24)
    for stream in (v, a):
        presentation = int(stream["duration_ts"]) * Fraction(stream["time_base"])
        if abs(presentation - duration) >= Fraction(1, 48000):
            raise ValueError("Unexpected presentation stream duration.")
    return {
        "frames": frames,
        "width": 1920,
        "height": 1080,
        "fps": 24,
        "audio_samples": frames * SAMPLES_PER_FRAME,
    }


def join(
    ffmpeg: Path, inputs: tuple[Path, ...], frames: tuple[int, ...], destination: Path
) -> None:
    args = ["-nostdin", "-v", "error", "-xerror", "-filter_complex_threads", "1", "-n"]
    filters: list[str] = []
    labels = []
    for i, (path, count) in enumerate(zip(inputs, frames, strict=True)):
        args.extend(("-i", str(path)))
        samples = count * SAMPLES_PER_FRAME
        filters.extend(
            (
                f"[{i}:v]settb=1/24,setpts=N[v{i}]",
                f"[{i}:a]apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB[a{i}]",
            )
        )
        labels.append(f"[v{i}][a{i}]")
    filters.append(f"{''.join(labels)}concat=n={len(inputs)}:v=1:a=1[video][audio]")
    args.extend(
        (
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[video]",
            "-map",
            "[audio]",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "24",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(destination),
        )
    )
    ProcessRunner().run(ffmpeg, args, timeout=1800)


def verify_decode(ffmpeg: Path, path: Path) -> None:
    ProcessRunner().run(
        ffmpeg,
        (
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ),
        timeout=600,
    )
