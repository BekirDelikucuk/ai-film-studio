"""Unit tests for strict video composition verification."""

from fractions import Fraction
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)


@pytest.fixture
def verifier(tmp_path):
    return FFmpegVideoCompositionVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        Mock(),
        Mock(),
        Mock(),
    )


@pytest.fixture
def stream():
    return {
        "codec_name": "h264",
        "width": 1920,
        "height": 1080,
        "pix_fmt": "yuv420p",
        "sample_aspect_ratio": "1:1",
        "color_range": "tv",
        "avg_frame_rate": "24/1",
        "time_base": "1/24000",
        "nb_read_frames": "4",
        "duration_ts": 4000,
    }


@pytest.fixture
def packets():
    return [
        {
            "pts": 0,
            "dts": -2000,
            "duration": 1000,
            "flags": "K__",
        },
        {
            "pts": 3000,
            "dts": -1000,
            "duration": 1000,
            "flags": "___",
        },
        {
            "pts": 1000,
            "dts": 0,
            "duration": 1000,
            "flags": "___",
        },
        {
            "pts": 2000,
            "dts": 1000,
            "duration": 1000,
            "flags": "___",
        },
    ]


def test_valid_video_profile(verifier, stream):
    verifier._validate_profile(
        stream,
        OutputProfile(),
        4,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "hevc"),
        ("width", 1280),
        ("height", 720),
        ("pix_fmt", "yuv444p"),
        ("sample_aspect_ratio", "4:3"),
        ("sample_aspect_ratio", None),
        ("color_range", "pc"),
        ("color_range", None),
        ("avg_frame_rate", "25/1"),
        ("avg_frame_rate", "24000/1001"),
        ("avg_frame_rate", "0/0"),
        ("nb_read_frames", "3"),
        ("nb_read_frames", "5"),
        ("nb_read_frames", True),
        ("width", 1920.0),
    ],
)
def test_invalid_video_profile(verifier, stream, field, value):
    stream[field] = value

    with pytest.raises(MediaValidationError):
        verifier._validate_profile(
            stream,
            OutputProfile(),
            4,
        )


def test_exact_b_frame_timeline(verifier, stream, packets):
    verifier._validate_exact_timeline(
        stream,
        packets,
        4,
        None,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("time_base", "1/1000"),
        ("time_base", "1/48000"),
        ("duration_ts", 3999),
        ("duration_ts", 4001),
        ("duration_ts", None),
    ],
)
def test_invalid_track_metadata(verifier, stream, packets, field, value):
    stream[field] = value

    with pytest.raises(MediaValidationError):
        verifier._validate_exact_timeline(
            stream,
            packets,
            4,
            None,
        )


def test_missing_video_packet(verifier, stream, packets):
    packets.pop()

    with pytest.raises(
        MediaValidationError,
        match="packet count",
    ):
        verifier._validate_exact_timeline(
            stream,
            packets,
            4,
            None,
        )


@pytest.mark.parametrize(
    "duration",
    [0, 999, 1001, -1000, None, True],
)
def test_invalid_packet_duration(verifier, stream, packets, duration):
    packets[0]["duration"] = duration

    with pytest.raises(MediaValidationError):
        verifier._validate_exact_timeline(
            stream,
            packets,
            4,
            None,
        )


@pytest.mark.parametrize(
    ("index", "field", "value"),
    [
        (0, "pts", 1),
        (1, "dts", -999),
        (2, "pts", 3000),
        (2, "pts", 4000),
        (2, "pts", -1000),
        (2, "dts", 2000),
        (2, "dts", -1000),
        (2, "dts", -2000),
        (2, "dts", None),
        (2, "pts", False),
    ],
)
def test_invalid_packet_timeline(verifier, stream, packets, index, field, value):
    packets[index][field] = value

    with pytest.raises(MediaValidationError):
        verifier._validate_exact_timeline(
            stream,
            packets,
            4,
            None,
        )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (1, 1),
        (-2000, -2000),
        ("1000", 1000),
        ("-1000", -1000),
        ("0", 0),
    ],
)
def test_valid_integer_metadata(verifier, value, expected):
    assert verifier._integer(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        True,
        False,
        1.0,
        1000.5,
        "",
        "N/A",
        "1.0",
        "1e3",
        " 1000",
        "+1000",
        None,
        [],
        {},
    ],
)
def test_invalid_integer_metadata(verifier, value):
    with pytest.raises(MediaValidationError):
        verifier._integer(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("24/1", Fraction(24)),
        ("1/24000", Fraction(1, 24000)),
        ("1/1000", Fraction(1, 1000)),
        ("48/2", Fraction(24)),
    ],
)
def test_valid_rational_metadata(verifier, value, expected):
    assert verifier._fraction(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "0/0",
        "1/0",
        "0/1",
        "-24/1",
        "24/-1",
        "24",
        "24.0",
        "",
        "N/A",
        " 24/1",
        "24/1/1",
        24,
        True,
        None,
    ],
)
def test_invalid_rational_metadata(verifier, value):
    with pytest.raises(MediaValidationError):
        verifier._fraction(value)


@pytest.mark.parametrize(
    ("timestamp", "expected"),
    [
        (0, 0),
        (24, 0),
        (-24, 0),
        (976, 1000),
        (1000, 1000),
        (1024, 1000),
        (-976, -1000),
        (-1024, -1000),
        (1499, 1000),
        (1500, 2000),
        (-1499, -1000),
        (-1500, -2000),
    ],
)
def test_timestamp_alignment(verifier, timestamp, expected):
    assert verifier._align_timestamp(timestamp) == expected


@pytest.mark.parametrize(
    ("suffix", "expected"),
    [
        (".mkv", "matroska"),
        (".MKV", "matroska"),
        (".mp4", "mov"),
        (".MP4", "mov"),
    ],
)
def test_supported_containers(verifier, suffix, expected):
    assert verifier._container(Path(f"video{suffix}")) == expected


@pytest.mark.parametrize(
    "suffix",
    [".avi", ".wav", ".txt", ""],
)
def test_unsupported_containers(verifier, suffix):
    with pytest.raises(MediaValidationError):
        verifier._container(Path(f"video{suffix}"))


def test_exact_timeline_pre_cancelled(verifier, stream, packets):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verifier._validate_exact_timeline(
            stream,
            packets,
            4,
            event,
        )


def test_exact_timeline_mid_loop_cancellation(verifier, stream, packets):
    event = Mock(spec=Event)

    event.is_set.side_effect = [
        False,
        False,
        True,
    ]

    with pytest.raises(ProcessCancelledError):
        verifier._validate_exact_timeline(
            stream,
            packets,
            4,
            event,
        )
