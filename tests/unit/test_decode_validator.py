"""Unit tests for strict media decode validation."""

import os
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.ports import (
    MediaDecodeValidator,
)
from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.infrastructure.decode_validator import (
    FFmpegDecodeValidator,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessResult,
    ProcessRunner,
)


@pytest.fixture
def media_path(tmp_path: Path) -> Path:
    path = tmp_path / "Film çekimi.mp4"
    path.write_bytes(b"media-fixture")
    return path.resolve()


@pytest.fixture
def fake_runner() -> Mock:
    runner = Mock(spec=ProcessRunner)

    runner.run.return_value = ProcessResult(
        command=(),
        returncode=0,
        stdout="",
        stderr="",
        elapsed_seconds=0.1,
    )

    return runner


@pytest.fixture
def validator(
    tmp_path: Path,
    fake_runner: Mock,
) -> FFmpegDecodeValidator:
    return FFmpegDecodeValidator(
        tmp_path / "ffmpeg.exe",
        fake_runner,
        timeout=45,
    )


def test_validator_implements_protocol(
    validator: FFmpegDecodeValidator,
    media_path: Path,
) -> None:
    provider: MediaDecodeValidator = validator

    provider.validate(media_path)


def test_strict_decode_arguments(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    event = Event()

    validator.validate(
        media_path,
        cancel_event=event,
    )

    call = fake_runner.run.call_args

    assert call.args[1] == [
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-abort_on",
        "empty_output+empty_output_stream",
        "-err_detect",
        "explode",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,wav",
        "-i",
        str(media_path),
        "-map",
        "0:v?",
        "-map",
        "0:a?",
        "-f",
        "null",
        "-",
    ]

    assert call.kwargs["timeout"] == 45
    assert call.kwargs["cancel_event"] is event


def test_default_timeout(
    fake_runner: Mock,
    media_path: Path,
    tmp_path: Path,
) -> None:
    validator = FFmpegDecodeValidator(
        tmp_path / "ffmpeg.exe",
        fake_runner,
    )

    validator.validate(media_path)

    assert fake_runner.run.call_args.kwargs["timeout"] == 120.0


@pytest.mark.parametrize(
    "extension",
    [".mp4", ".mkv", ".wav", ".MP4", ".MKV", ".WAV"],
)
def test_supported_extensions(
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
    extension: str,
) -> None:
    path = tmp_path / f"media{extension}"
    path.write_bytes(b"fixture")

    validator.validate(path)


@pytest.mark.parametrize(
    "extension",
    [".avi", ".txt", ".png", ".mov", ".exe"],
)
def test_unsupported_extensions_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    tmp_path: Path,
    extension: str,
) -> None:
    path = tmp_path / f"media{extension}"
    path.touch()

    with pytest.raises(
        MediaValidationError,
        match="Unsupported media extension",
    ):
        validator.validate(path)

    fake_runner.run.assert_not_called()


def test_relative_path_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
) -> None:
    with pytest.raises(
        MediaValidationError,
        match="must be absolute",
    ):
        validator.validate(Path("video.mp4"))

    fake_runner.run.assert_not_called()


def test_missing_media_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    tmp_path: Path,
) -> None:
    with pytest.raises(MediaValidationError):
        validator.validate(tmp_path / "missing.mp4")

    fake_runner.run.assert_not_called()


def test_directory_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    tmp_path: Path,
) -> None:
    directory = tmp_path / "video.mp4"
    directory.mkdir()

    with pytest.raises(
        MediaValidationError,
        match="not a file",
    ):
        validator.validate(directory)

    fake_runner.run.assert_not_called()


@pytest.mark.parametrize(
    "value",
    [
        r"\\server\share\video.mp4",
        r"\\?\C:\media\video.mp4",
        r"\\.\C:\media\video.mp4",
    ],
)
def test_network_and_device_paths_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    value: str,
) -> None:
    if os.name != "nt":
        pytest.skip("Windows media path test.")

    with pytest.raises(MediaValidationError):
        validator.validate(Path(value))

    fake_runner.run.assert_not_called()


def test_process_failure_wrapped(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    original = ProcessExecutionError("Invalid media data")

    fake_runner.run.side_effect = original

    with pytest.raises(
        MediaValidationError,
        match="Media decoding failed",
    ) as error:
        validator.validate(media_path)

    assert error.value.__cause__ is original


@pytest.mark.parametrize(
    "error_type",
    [ProcessTimeoutError, ProcessCancelledError],
)
def test_process_control_errors_preserved(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    media_path: Path,
    error_type: type[ProcessExecutionError],
) -> None:
    fake_runner.run.side_effect = error_type("Process stopped")

    with pytest.raises(error_type):
        validator.validate(media_path)


def test_nonzero_returncode_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    fake_runner.run.return_value = ProcessResult(
        command=(),
        returncode=1,
        stdout="",
        stderr="",
        elapsed_seconds=0.1,
    )

    with pytest.raises(
        MediaValidationError,
        match="exit code 1",
    ):
        validator.validate(media_path)


def test_stderr_errors_rejected(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    fake_runner.run.return_value = ProcessResult(
        command=(),
        returncode=0,
        stdout="",
        stderr="Corrupted video frame",
        elapsed_seconds=0.1,
    )

    with pytest.raises(
        MediaValidationError,
        match="reported decoding errors",
    ):
        validator.validate(media_path)


def test_whitespace_stderr_accepted(
    validator: FFmpegDecodeValidator,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    fake_runner.run.return_value = ProcessResult(
        command=(),
        returncode=0,
        stdout="",
        stderr=" \n",
        elapsed_seconds=0.1,
    )

    validator.validate(media_path)


def test_source_file_not_modified(
    validator: FFmpegDecodeValidator,
    media_path: Path,
) -> None:
    original = media_path.read_bytes()

    validator.validate(media_path)

    assert media_path.read_bytes() == original


def test_no_output_file_created(
    validator: FFmpegDecodeValidator,
    media_path: Path,
) -> None:
    directory = media_path.parent
    original_files = set(directory.iterdir())

    validator.validate(media_path)

    assert set(directory.iterdir()) == original_files
