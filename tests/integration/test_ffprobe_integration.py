"""Integration tests for local FFprobe media inspection."""

import wave
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from ai_film_studio.domain.errors import (
    DependencyError,
    MediaValidationError,
)
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
    FFmpegExecutables,
)
from ai_film_studio.infrastructure.ffprobe import (
    FFprobeAdapter,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessRunner,
)


@pytest.fixture
def executables() -> FFmpegExecutables:
    try:
        return FFmpegDiscovery().discover()
    except DependencyError as exc:
        pytest.skip(f"Local FFmpeg unavailable: {exc}")


@pytest.fixture
def adapter(
    executables: FFmpegExecutables,
) -> FFprobeAdapter:
    return FFprobeAdapter(
        executables.ffprobe,
        ProcessRunner(),
    )


def _create_video(
    executables: FFmpegExecutables,
    path: Path,
    audio_codec: str,
) -> None:
    ProcessRunner().run(
        executables.ffmpeg,
        [
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x180:r=24",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            "0.5",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            audio_codec,
            str(path),
        ],
        timeout=30,
    )


def test_real_mp4_metadata(
    executables: FFmpegExecutables,
    adapter: FFprobeAdapter,
    tmp_path: Path,
) -> None:
    path = tmp_path / "Test video.mp4"

    _create_video(executables, path, "aac")

    result = adapter.inspect(
        path,
        count_frames=True,
    )

    assert "mp4" in result.format_names
    assert result.duration_seconds == Decimal("0.5")
    assert result.file_size_bytes == path.stat().st_size
    assert result.stream_count == 2

    video = result.video_streams[0]
    audio = result.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 320
    assert video.height == 180
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == Fraction(24, 1)
    assert video.reported_frame_count == 12
    assert video.counted_frame_count == 12

    assert audio.codec_name == "aac"
    assert audio.sample_rate == 48000
    assert audio.channels == 2


def test_real_mkv_metadata(
    executables: FFmpegExecutables,
    adapter: FFprobeAdapter,
    tmp_path: Path,
) -> None:
    path = tmp_path / "intermediate.mkv"

    _create_video(
        executables,
        path,
        "pcm_s16le",
    )

    result = adapter.inspect(
        path,
        count_frames=True,
    )

    assert "matroska" in result.format_names
    assert result.stream_count == 2
    assert result.video_streams[0].counted_frame_count == 12

    audio = result.audio_streams[0]

    assert audio.codec_name == "pcm_s16le"
    assert audio.sample_rate == 48000
    assert audio.channels == 2


def test_real_wav_metadata(
    adapter: FFprobeAdapter,
    tmp_path: Path,
) -> None:
    path = tmp_path / "audio.wav"

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(bytes(48000))

    result = adapter.inspect(path)

    assert "wav" in result.format_names
    assert result.duration_seconds == Decimal("1")
    assert result.video_streams == ()
    assert len(result.audio_streams) == 1

    stream = result.audio_streams[0]

    assert stream.codec_name == "pcm_s16le"
    assert stream.sample_rate == 24000
    assert stream.channels == 1


def test_real_corrupted_media_rejected(
    adapter: FFprobeAdapter,
    tmp_path: Path,
) -> None:
    path = tmp_path / "corrupted.mp4"
    path.write_bytes(b"Not a valid MP4 file.")

    with pytest.raises(MediaValidationError):
        adapter.inspect(path)
