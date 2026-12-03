"""Mix bounded local PCM inputs at exact frame boundaries."""

import array
import math
import wave
from collections.abc import Sequence
from pathlib import Path

from ai_film_studio.audio_subtitles.models import AudioTrack
from ai_film_studio.infrastructure.audio_normalizer import SAMPLES_PER_FRAME
from ai_film_studio.infrastructure.process_runner import ProcessRunner


def _filters(tracks: Sequence[AudioTrack], samples: int) -> str:
    if not tracks:
        return f"[0:a]atrim=end_sample={samples}[mix]"
    parts = []
    for index, track in enumerate(tracks):
        delay = track.start_frame * SAMPLES_PER_FRAME
        parts.append(
            f"[{index}:a]aformat=sample_fmts=flt:sample_rates=48000:channel_layouts=stereo,"
            f"volume={track.gain_db}dB,adelay={delay}S:all=1,"
            f"apad=whole_len={samples},atrim=end_sample={samples}[clip{index}]"
        )
    clips = "".join(f"[clip{i}]" for i in range(len(tracks)))
    parts.append(f"{clips}amix=inputs={len(tracks)}:normalize=0:duration=longest[mix]")
    return ";".join(parts)


def mix(
    executable: Path,
    tracks: Sequence[AudioTrack],
    inputs: Sequence[Path],
    duration_frames: int,
    workspace: Path,
) -> float:
    if len(tracks) != len(inputs):
        raise ValueError("Mix requires one verified input per track.")
    samples = duration_frames * SAMPLES_PER_FRAME
    raw = workspace / "mix.f32"
    args = ["-nostdin", "-v", "error", "-xerror", "-filter_complex_threads", "1", "-n"]
    for path in inputs:
        args.extend(("-f", "wav", "-i", str(path)))
    if not inputs:
        args.extend(("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"))
    args.extend(
        (
            "-filter_complex",
            _filters(tracks, samples),
            "-map",
            "[mix]",
            "-c:a",
            "pcm_f32le",
            "-f",
            "f32le",
            str(raw),
        )
    )
    ProcessRunner().run(executable, args, timeout=120)
    if raw.stat().st_size != samples * 8:
        raise ValueError("Mixed audio does not have the exact planned sample count.")
    peak = 0.0
    with raw.open("rb") as source, wave.open(str(workspace / "master.wav"), "wb") as master:
        master.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
        while chunk := source.read(65536):
            floats = array.array("f")
            floats.frombytes(chunk)
            if any(not math.isfinite(value) or abs(value) > 1 for value in floats):
                raise ValueError("Audio mix would clip. Reduce approved track gains.")
            peak = max(peak, max(map(abs, floats), default=0.0))
            pcm = array.array("h", (round(value * 32767) for value in floats))
            master.writeframesraw(pcm.tobytes())
    raw.unlink()
    return peak
