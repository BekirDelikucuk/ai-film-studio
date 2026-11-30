"""Integration tests for real local FFmpeg processes."""

import pytest

from ai_film_studio.domain.errors import DependencyError
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
    FFmpegExecutables,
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


def test_real_ffmpeg_version(
    executables: FFmpegExecutables,
) -> None:
    result = ProcessRunner().run(
        executables.ffmpeg,
        ["-version"],
        timeout=10,
    )

    assert result.returncode == 0
    assert result.stdout.startswith("ffmpeg version ")


def test_real_ffprobe_version(
    executables: FFmpegExecutables,
) -> None:
    result = ProcessRunner().run(
        executables.ffprobe,
        ["-version"],
        timeout=10,
    )

    assert result.returncode == 0
    assert result.stdout.startswith("ffprobe version ")


def test_real_ffmpeg_encoders(
    executables: FFmpegExecutables,
) -> None:
    result = ProcessRunner().run(
        executables.ffmpeg,
        ["-hide_banner", "-encoders"],
        timeout=10,
    )

    assert "libx264" in result.stdout
    assert "aac" in result.stdout
    assert "pcm_s16le" in result.stdout


def test_real_ffmpeg_filters(
    executables: FFmpegExecutables,
) -> None:
    result = ProcessRunner().run(
        executables.ffmpeg,
        ["-hide_banner", "-filters"],
        timeout=10,
    )

    required_filters = (
        "zoompan",
        "scale",
        "crop",
        "fps",
        "apad",
        "aresample",
        "atrim",
        "concat",
        "anullsrc",
    )

    for name in required_filters:
        assert name in result.stdout
