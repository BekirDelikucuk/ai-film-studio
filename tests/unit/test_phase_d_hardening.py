"""Critical Phase D failure path regression tests."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    RenderError,
)
from ai_film_studio.infrastructure.audio_normalizer import FFmpegAudioNormalizer
from ai_film_studio.infrastructure.complete_shot_renderer import (
    FFmpegCompleteShotRenderer,
)
from ai_film_studio.infrastructure.complete_shot_verifier import (
    FFmpegCompleteShotVerifier,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult
from ai_film_studio.infrastructure.shot_renderer import FFmpegShotRenderer


@pytest.fixture
def video_renderer(tmp_path):
    return FFmpegShotRenderer(
        tmp_path / "ffmpeg.exe",
        Mock(),
        Mock(),
        Mock(),
    )


@pytest.fixture
def audio_normalizer(tmp_path):
    return FFmpegAudioNormalizer(
        tmp_path / "ffmpeg.exe",
        Mock(),
        Mock(),
        Mock(),
        Mock(),
    )


@pytest.fixture
def verifier(tmp_path):
    return FFmpegCompleteShotVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        Mock(),
        Mock(),
        Mock(),
    )


@pytest.mark.parametrize(
    "kind",
    ["relative", "directory", "missing", "unsupported-extension"],
)
def test_invalid_image_path(video_renderer, tmp_path, kind):
    if kind == "relative":
        path = Path("image.png")

    elif kind == "directory":
        path = tmp_path / "folder.png"
        path.mkdir()

    elif kind == "missing":
        path = tmp_path / "missing.png"

    else:
        path = tmp_path / "image.txt"
        path.write_bytes(b"invalid image")

    with pytest.raises(RenderError):
        video_renderer._validate_image_path(path)


@pytest.mark.parametrize(
    "kind",
    ["relative", "wrong-extension", "missing-parent", "file-parent"],
)
def test_invalid_video_output(video_renderer, tmp_path, kind):
    if kind == "relative":
        path = Path("complete.mkv")

    elif kind == "wrong-extension":
        path = tmp_path / "complete.mp4"

    elif kind == "missing-parent":
        path = tmp_path / "missing" / "complete.mkv"

    else:
        parent = tmp_path / "file"
        parent.write_bytes(b"not a directory")
        path = parent / "complete.mkv"

    with pytest.raises(RenderError):
        video_renderer._validate_output_path(path)


def test_invalid_complete_output_parent(tmp_path):
    parent = tmp_path / "file"
    parent.write_bytes(b"not a directory")

    with pytest.raises(RenderError):
        FFmpegCompleteShotRenderer._validate_output(parent / "complete.mkv")


def test_resolved_destination_collision(tmp_path, monkeypatch):
    from ai_film_studio.infrastructure import complete_shot_renderer

    target = tmp_path / "complete.mkv"

    collision = Mock(side_effect=[False, True])

    monkeypatch.setattr(
        complete_shot_renderer.os.path,
        "lexists",
        collision,
    )

    with pytest.raises(OutputExistsError):
        FFmpegCompleteShotRenderer._validate_output(target)


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [(1, ""), (0, "unexpected error")],
)
def test_verifier_rejects_process_errors(verifier, tmp_path, returncode, stderr):
    verifier._runner.run.return_value = ProcessResult(
        ("ffprobe",),
        returncode,
        "{}",
        stderr,
        0.01,
    )

    with pytest.raises(MediaValidationError):
        verifier._inspect_packets(
            tmp_path / "video.mkv",
            None,
        )


def test_invalid_audio_output_parent(audio_normalizer, tmp_path):
    parent = tmp_path / "file"
    parent.write_bytes(b"not a directory")

    with pytest.raises(RenderError):
        audio_normalizer._validate_output(parent / "audio.wav")


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [(1, ""), (0, "unexpected error")],
)
def test_audio_process_result_rejected(audio_normalizer, returncode, stderr):
    audio_normalizer._runner.run.return_value = ProcessResult(
        ("ffmpeg",),
        returncode,
        "",
        stderr,
        0.01,
    )

    with pytest.raises(RenderError):
        audio_normalizer._execute([], None)
