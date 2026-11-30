"""Unit tests for complete shot media verification."""

from copy import deepcopy
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.complete_shot_verifier import (
    FFmpegCompleteShotVerifier,
)

HASH_A = "SHA256:" + "a" * 64
HASH_B = "SHA256:" + "b" * 64
HASH_C = "SHA256:" + "c" * 64


@pytest.fixture
def verifier(tmp_path: Path) -> FFmpegCompleteShotVerifier:
    return FFmpegCompleteShotVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        Mock(),
        Mock(),
        Mock(),
    )


@pytest.fixture
def packets():
    video = {
        "index": 0,
        "codec_type": "video",
        "sample_aspect_ratio": "1:1",
        "color_range": "tv",
        "extradata_hash": HASH_C,
    }

    video_packets = [
        {
            "stream_index": 0,
            "pts_time": "0.000000",
            "data_hash": HASH_A,
        },
        {
            "stream_index": 0,
            "pts_time": "0.042000",
            "data_hash": HASH_B,
        },
    ]

    before = {
        "streams": [deepcopy(video)],
        "packets": deepcopy(video_packets),
        "format": {"duration": "0.084000"},
    }

    after = {
        "streams": [
            deepcopy(video),
            {
                "index": 1,
                "codec_type": "audio",
            },
        ],
        "packets": deepcopy(video_packets)
        + [
            {
                "stream_index": 1,
                "pts_time": "0.000000",
                "size": "8000",
            },
            {
                "stream_index": 1,
                "pts_time": "0.042000",
                "size": "8000",
            },
        ],
        "format": {"duration": "0.084000"},
    }

    return before, after


def verify_packets(verifier, packets):
    before, after = packets

    verifier._verify_packets(
        before,
        after,
        2,
        4000,
        OutputProfile(),
    )


def test_valid_packets(verifier, packets):
    verify_packets(verifier, packets)


def test_video_hash_mismatch(verifier, packets):
    _, after = packets
    after["packets"][0]["data_hash"] = HASH_C

    with pytest.raises(
        MediaValidationError,
        match="Video packet SHA-256 mismatch",
    ):
        verify_packets(verifier, packets)


def test_extradata_hash_mismatch(verifier, packets):
    _, after = packets
    after["streams"][0]["extradata_hash"] = HASH_A

    with pytest.raises(
        MediaValidationError,
        match="extradata SHA-256 mismatch",
    ):
        verify_packets(verifier, packets)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sample_aspect_ratio", "4:3"),
        ("sample_aspect_ratio", "N/A"),
        ("color_range", "pc"),
        ("color_range", "unknown"),
    ],
)
def test_invalid_video_geometry(verifier, packets, field, value):
    _, after = packets
    after["streams"][0][field] = value

    with pytest.raises(
        MediaValidationError,
        match="aspect ratio or color range",
    ):
        verify_packets(verifier, packets)


def test_missing_video_stream(verifier, packets):
    _, after = packets
    after["streams"].pop(0)

    with pytest.raises(
        MediaValidationError,
        match="exactly one video stream",
    ):
        verify_packets(verifier, packets)


def test_missing_audio_stream(verifier, packets):
    _, after = packets
    after["streams"].pop(1)

    with pytest.raises(
        MediaValidationError,
        match="exactly one audio stream",
    ):
        verify_packets(verifier, packets)


def test_extra_stream(verifier, packets):
    _, after = packets

    after["streams"].append({"index": 2, "codec_type": "subtitle"})

    with pytest.raises(
        MediaValidationError,
        match="Unexpected intermediate stream count",
    ):
        verify_packets(verifier, packets)


@pytest.mark.parametrize("side", [0, 1])
def test_missing_video_packet(verifier, packets, side):
    packets[side]["packets"].pop(0)

    with pytest.raises(
        MediaValidationError,
        match="Unexpected video packet count",
    ):
        verify_packets(verifier, packets)


def test_video_pts_changed(verifier, packets):
    _, after = packets
    after["packets"][1]["pts_time"] = "0.041000"

    with pytest.raises(
        MediaValidationError,
        match="timestamps changed",
    ):
        verify_packets(verifier, packets)


def test_nonzero_initial_video_pts(verifier, packets):
    for payload in packets:
        payload["packets"][0]["pts_time"] = "0.001000"

    with pytest.raises(
        MediaValidationError,
        match="Video must start at zero",
    ):
        verify_packets(verifier, packets)


def test_video_pts_outside_tolerance(verifier, packets):
    for payload in packets:
        payload["packets"][1]["pts_time"] = "0.043000"

    with pytest.raises(
        MediaValidationError,
        match="Video PTS outside tolerance",
    ):
        verify_packets(verifier, packets)


def test_missing_audio_packets(verifier, packets):
    _, after = packets
    after["packets"] = after["packets"][:2]

    with pytest.raises(
        MediaValidationError,
        match="Missing PCM audio packets",
    ):
        verify_packets(verifier, packets)


def test_nonzero_initial_audio_pts(verifier, packets):
    _, after = packets
    after["packets"][2]["pts_time"] = "0.001000"

    with pytest.raises(
        MediaValidationError,
        match="Audio must start at zero",
    ):
        verify_packets(verifier, packets)


def test_audio_pts_outside_tolerance(verifier, packets):
    _, after = packets
    after["packets"][3]["pts_time"] = "0.043000"

    with pytest.raises(
        MediaValidationError,
        match="Audio PTS outside tolerance",
    ):
        verify_packets(verifier, packets)


@pytest.mark.parametrize("size", ["0", "-4", "8001"])
def test_invalid_pcm_packet_size(verifier, packets, size):
    _, after = packets
    after["packets"][3]["size"] = size

    with pytest.raises(
        MediaValidationError,
        match="Invalid PCM audio packet size",
    ):
        verify_packets(verifier, packets)


@pytest.mark.parametrize("size", ["7996", "8004"])
def test_incorrect_pcm_sample_count(verifier, packets, size):
    _, after = packets
    after["packets"][3]["size"] = size

    with pytest.raises(
        MediaValidationError,
        match="Unexpected PCM packet sample count",
    ):
        verify_packets(verifier, packets)


@pytest.mark.parametrize(
    "duration",
    ["0.080000", "0.087000"],
)
def test_container_duration_error(verifier, packets, duration):
    _, after = packets
    after["format"]["duration"] = duration

    with pytest.raises(
        MediaValidationError,
        match="Container duration outside tolerance",
    ):
        verify_packets(verifier, packets)


@pytest.mark.parametrize(
    "value",
    [
        None,
        123,
        "",
        "MD5:" + "a" * 64,
        "SHA256:" + "a" * 63,
        "SHA256:" + "a" * 65,
        "SHA256:" + "z" * 64,
        "SHA256" + "a" * 64,
    ],
)
def test_invalid_hash_rejected(verifier, value):
    with pytest.raises(MediaValidationError):
        verifier._validated_hash(value)


def test_valid_hash_normalization(verifier):
    assert verifier._validated_hash("SHA256:" + "A" * 64) == "a" * 64


def test_cancelled_verification(verifier):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verifier._check_cancelled(event)
