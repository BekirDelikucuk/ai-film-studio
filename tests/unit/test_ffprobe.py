"""Tests for FFprobe JSON parsing and local inspection."""

import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.ports import MediaProbe
from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.infrastructure.ffprobe import (
    FFprobeAdapter,
    parse_metadata,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessResult,
    ProcessRunner,
)


def _payload(
    *,
    stream_updates: dict[str, object] | None = None,
    format_updates: dict[str, object] | None = None,
) -> str:
    video: dict[str, object] = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "h264",
        "width": 1920,
        "height": 1080,
        "pix_fmt": "yuv420p",
        "avg_frame_rate": "24/1",
        "r_frame_rate": "24/1",
        "time_base": "1/12288",
        "duration": "5.000000",
        "duration_ts": 61440,
        "nb_frames": "120",
    }

    audio = {
        "index": 1,
        "codec_type": "audio",
        "codec_name": "aac",
        "sample_rate": "48000",
        "channels": 2,
        "channel_layout": "stereo",
        "sample_fmt": "fltp",
        "avg_frame_rate": "0/0",
        "r_frame_rate": "0/0",
        "time_base": "1/48000",
        "duration": "5.000000",
        "duration_ts": 240000,
        "initial_padding": 1024,
        "nb_frames": "236",
    }

    container: dict[str, object] = {
        "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        "nb_streams": 2,
        "duration": "5.000000",
        "size": "4468779",
        "bit_rate": "7150046",
        "start_time": "0.000000",
    }

    if stream_updates:
        video.update(stream_updates)

    if format_updates:
        container.update(format_updates)

    return json.dumps(
        {
            "streams": [video, audio],
            "format": container,
        }
    )


def test_parse_realistic_mp4_metadata() -> None:
    path = Path("video.mp4")
    result = parse_metadata(_payload(), path)

    assert result.path == path
    assert result.stream_count == 2
    assert "mp4" in result.format_names
    assert result.file_size_bytes == 4468779
    assert result.duration_seconds == Decimal("5.000000")

    video = result.video_streams[0]
    audio = result.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == Fraction(24, 1)
    assert video.nominal_frame_rate == Fraction(24, 1)
    assert video.time_base == Fraction(1, 12288)
    assert video.duration_ts == 61440
    assert video.reported_frame_count == 120
    assert video.counted_frame_count is None

    assert audio.codec_name == "aac"
    assert audio.sample_rate == 48000
    assert audio.channels == 2
    assert audio.channel_layout == "stereo"
    assert audio.initial_padding == 1024
    assert audio.duration_ts == 240000
    assert audio.reported_frame_count == 236
    assert audio.average_frame_rate is None


def test_reported_and_counted_frames_are_separate() -> None:
    result = parse_metadata(
        _payload(stream_updates={"nb_read_frames": "119"}),
        Path("video.mp4"),
    )

    video = result.video_streams[0]

    assert video.reported_frame_count == 120
    assert video.counted_frame_count == 119


def test_counted_frames_without_reported_frames() -> None:
    result = parse_metadata(
        _payload(
            stream_updates={
                "nb_frames": "N/A",
                "nb_read_frames": "120",
            }
        ),
        Path("video.mkv"),
    )

    video = result.video_streams[0]

    assert video.reported_frame_count is None
    assert video.counted_frame_count == 120


def test_fractional_frame_rate_preserved() -> None:
    result = parse_metadata(
        _payload(
            stream_updates={
                "avg_frame_rate": "30000/1001",
            }
        ),
        Path("video.mp4"),
    )

    assert result.video_streams[0].average_frame_rate == (Fraction(30000, 1001))


def test_unavailable_metadata_preserved() -> None:
    result = parse_metadata(
        _payload(
            stream_updates={
                "nb_frames": "N/A",
                "duration": None,
                "avg_frame_rate": "0/0",
            },
            format_updates={"duration": "N/A"},
        ),
        Path("video.mkv"),
    )

    video = result.video_streams[0]

    assert result.duration_seconds is None
    assert video.duration_seconds is None
    assert video.reported_frame_count is None
    assert video.average_frame_rate is None


def test_negative_start_time_preserved() -> None:
    result = parse_metadata(
        _payload(format_updates={"start_time": "-0.021333"}),
        Path("video.mp4"),
    )

    assert result.start_time == Decimal("-0.021333")


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "{",
        "null",
        "[]",
        "{}",
        '{"streams": [], "format": {}}',
        '{"streams": [null], "format": {}}',
    ],
)
def test_invalid_json_structure_rejected(
    payload: str,
) -> None:
    with pytest.raises(MediaValidationError):
        parse_metadata(payload, Path("video.mp4"))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("index", True),
        ("index", None),
        ("index", -1),
        ("codec_type", None),
        ("width", 0),
        ("height", -1),
        ("nb_frames", "12.5"),
        ("nb_frames", False),
        ("nb_frames", -1),
        ("avg_frame_rate", "24/0"),
        ("avg_frame_rate", "invalid"),
        ("time_base", "0/0"),
        ("duration", "NaN"),
        ("duration", "Infinity"),
        ("duration", "-1"),
        ("sample_rate", 0),
        ("channels", 0),
    ],
)
def test_invalid_stream_metadata_rejected(
    field: str,
    value: object,
) -> None:
    with pytest.raises(MediaValidationError):
        parse_metadata(
            _payload(stream_updates={field: value}),
            Path("video.mp4"),
        )


def test_duplicate_stream_indices_rejected() -> None:
    with pytest.raises(
        MediaValidationError,
        match="Duplicate",
    ):
        parse_metadata(
            _payload(stream_updates={"index": 1}),
            Path("video.mp4"),
        )


def test_stream_count_mismatch_rejected() -> None:
    with pytest.raises(
        MediaValidationError,
        match="count mismatch",
    ):
        parse_metadata(
            _payload(format_updates={"nb_streams": 3}),
            Path("video.mp4"),
        )


def test_missing_format_name_rejected() -> None:
    with pytest.raises(MediaValidationError):
        parse_metadata(
            _payload(format_updates={"format_name": None}),
            Path("video.mp4"),
        )


@pytest.fixture
def media_path(tmp_path: Path) -> Path:
    path = tmp_path / "Film çekimi.mp4"
    path.write_bytes(b"fixture")
    return path.resolve()


@pytest.fixture
def fake_runner() -> Mock:
    runner = Mock(spec=ProcessRunner)

    runner.run.return_value = ProcessResult(
        command=(),
        returncode=0,
        stdout=_payload(),
        stderr="",
        elapsed_seconds=0.1,
    )

    return runner


@pytest.fixture
def adapter(
    tmp_path: Path,
    fake_runner: Mock,
) -> FFprobeAdapter:
    return FFprobeAdapter(
        tmp_path / "ffprobe.exe",
        fake_runner,
        timeout=15,
    )


def test_adapter_implements_protocol(
    adapter: FFprobeAdapter,
    media_path: Path,
) -> None:
    provider: MediaProbe = adapter

    result = provider.inspect(media_path)

    assert result.stream_count == 2


def test_adapter_arguments(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    event = Event()

    adapter.inspect(
        media_path,
        cancel_event=event,
    )

    call = fake_runner.run.call_args

    assert call.args[1] == [
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,wav",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        "-i",
        str(media_path),
    ]

    assert call.kwargs["timeout"] == 15
    assert call.kwargs["cancel_event"] is event


def test_adapter_requests_frame_counting(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    adapter.inspect(media_path, count_frames=True)

    arguments = fake_runner.run.call_args.args[1]

    assert "-count_frames" in arguments


def test_relative_path_rejected(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
) -> None:
    with pytest.raises(MediaValidationError):
        adapter.inspect(Path("video.mp4"))

    fake_runner.run.assert_not_called()


def test_missing_file_rejected(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    tmp_path: Path,
) -> None:
    with pytest.raises(MediaValidationError):
        adapter.inspect(tmp_path / "missing.mp4")

    fake_runner.run.assert_not_called()


def test_unsupported_extension_rejected(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    tmp_path: Path,
) -> None:
    path = tmp_path / "video.avi"
    path.touch()

    with pytest.raises(
        MediaValidationError,
        match="Unsupported media extension",
    ):
        adapter.inspect(path)

    fake_runner.run.assert_not_called()


def test_process_failure_wrapped(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    original = ProcessExecutionError("FFprobe failed")
    fake_runner.run.side_effect = original

    with pytest.raises(MediaValidationError) as error:
        adapter.inspect(media_path)

    assert error.value.__cause__ is original


@pytest.mark.parametrize(
    "error_type",
    [ProcessTimeoutError, ProcessCancelledError],
)
def test_process_control_errors_preserved(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    media_path: Path,
    error_type: type[ProcessExecutionError],
) -> None:
    fake_runner.run.side_effect = error_type("Stopped")

    with pytest.raises(error_type):
        adapter.inspect(media_path)


def test_stderr_media_errors_rejected(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    media_path: Path,
) -> None:
    fake_runner.run.return_value = ProcessResult(
        command=(),
        returncode=0,
        stdout=_payload(),
        stderr="Invalid media data",
        elapsed_seconds=0.1,
    )

    with pytest.raises(
        MediaValidationError,
        match="reported media errors",
    ):
        adapter.inspect(media_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", ""),
        ("codec_name", 42),
        ("duration", True),
        ("duration", "not-a-number"),
        ("time_base", "0/1"),
        ("width", 1.5),
        ("nb_frames", "invalid"),
    ],
)
def test_additional_invalid_metadata_rejected(
    field: str,
    value: object,
) -> None:
    with pytest.raises(MediaValidationError):
        parse_metadata(
            _payload(stream_updates={field: value}),
            Path("video.mp4"),
        )


def test_zero_frame_rate_is_unavailable() -> None:
    result = parse_metadata(
        _payload(
            stream_updates={
                "avg_frame_rate": "0/1",
                "r_frame_rate": "0/1",
            }
        ),
        Path("video.mp4"),
    )

    video = result.video_streams[0]

    assert video.average_frame_rate is None
    assert video.nominal_frame_rate is None


def test_empty_format_component_rejected() -> None:
    with pytest.raises(
        MediaValidationError,
        match="Invalid media format names",
    ):
        parse_metadata(
            _payload(format_updates={"format_name": "mov,,mp4"}),
            Path("video.mp4"),
        )


@pytest.mark.parametrize(
    "constant",
    ["NaN", "Infinity", "-Infinity"],
)
def test_nonstandard_json_constants_rejected(
    constant: str,
) -> None:
    payload = '{"extra": ' + constant + ", " + _payload()[1:]

    with pytest.raises(
        MediaValidationError,
        match="Invalid JSON numeric constant",
    ):
        parse_metadata(payload, Path("video.mp4"))


@pytest.mark.parametrize(
    "payload",
    [
        '{"streams": [], "streams": []}',
        '{"streams": [{"index": 0, "index": 1}]}',
    ],
)
def test_duplicate_json_keys_rejected(
    payload: str,
) -> None:
    with pytest.raises(
        MediaValidationError,
        match="Duplicate JSON metadata key",
    ):
        parse_metadata(payload, Path("video.mp4"))


@pytest.mark.parametrize(
    "value",
    [
        r"\\server\share\video.mp4",
        r"\\?\C:\media\video.mp4",
        r"\\.\C:\media\video.mp4",
    ],
)
def test_network_and_device_media_paths_rejected(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    value: str,
) -> None:
    import os

    if os.name != "nt":
        pytest.skip("Windows media path test.")

    with pytest.raises(MediaValidationError):
        adapter.inspect(Path(value))

    fake_runner.run.assert_not_called()


def test_directory_as_media_rejected(
    adapter: FFprobeAdapter,
    fake_runner: Mock,
    tmp_path: Path,
) -> None:
    directory = tmp_path / "directory.mp4"
    directory.mkdir()

    with pytest.raises(
        MediaValidationError,
        match="not a file",
    ):
        adapter.inspect(directory)

    fake_runner.run.assert_not_called()
