"""Test strict FFprobe packet JSON validation."""

import json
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
from ai_film_studio.infrastructure.process_runner import ProcessResult


@pytest.fixture
def payload():
    return {
        "streams": [
            {"index": 0, "codec_type": "video"},
            {"index": 1, "codec_type": "audio"},
        ],
        "packets": [
            {
                "stream_index": 0,
                "pts_time": "0.000000",
            },
            {
                "stream_index": 1,
                "pts_time": "0.000000",
                "size": "8000",
            },
        ],
        "format": {"duration": "0.042000"},
    }


@pytest.fixture
def verifier(tmp_path):
    return FFmpegCompleteShotVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        Mock(),
        Mock(),
        Mock(),
    )


def test_valid_structure(verifier, payload):
    verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    ("section", "value"),
    [
        ("streams", None),
        ("streams", {}),
        ("streams", []),
        ("packets", None),
        ("packets", {}),
        ("packets", []),
        ("format", None),
        ("format", []),
    ],
)
def test_invalid_sections(verifier, payload, section, value):
    payload[section] = value

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    "index",
    [True, False, -1, 1.5, "0", None],
)
def test_invalid_stream_index(verifier, payload, index):
    payload["streams"][0]["index"] = index

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


def test_duplicate_stream_index(verifier, payload):

    payload["streams"][1]["index"] = 0

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    "index",
    [True, False, -1, 99, "0", 0.0, None],
)
def test_invalid_packet_index(verifier, payload, index):
    payload["packets"][0]["stream_index"] = index

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    "size",
    [True, False, 8000.5, 8000.0, None, "8.5", "-4", ""],
)
def test_invalid_pcm_size(verifier, payload, size):
    payload["packets"][1]["size"] = size

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    "timestamp",
    [None, True, 0, 0.0, []],
)
def test_invalid_timestamp_type(verifier, payload, timestamp):
    payload["packets"][0]["pts_time"] = timestamp

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    "constant",
    ["NaN", "Infinity", "-Infinity"],
)
def test_nonstandard_json_constant(verifier, constant):
    with pytest.raises(ValueError):
        json.loads(
            '{"number":' + constant + "}",
            parse_constant=verifier._reject_json_constant,
        )


def test_duplicate_json_key(verifier):

    with pytest.raises(ValueError, match="Duplicate JSON key"):
        json.loads(
            '{"index":0,"index":1}',
            object_pairs_hook=verifier._unique_json_object,
        )


@pytest.mark.parametrize(
    "text",
    [
        '{"streams":[],"streams":[]}',
        '{"value":NaN}',
        '{"value":Infinity}',
    ],
)
def test_invalid_json_rejected_by_inspector(verifier, tmp_path, text):
    verifier._runner.run.return_value = ProcessResult(
        ("ffprobe",),
        0,
        text,
        "",
        0.01,
    )

    with pytest.raises(
        MediaValidationError,
        match="Invalid FFprobe packet JSON",
    ):
        verifier._inspect_packets(
            tmp_path / "video.mkv",
            None,
        )


def test_inspector_restricts_output_fields(verifier, tmp_path, payload):
    verifier._runner.run.return_value = ProcessResult(
        ("ffprobe",),
        0,
        json.dumps(payload),
        "",
        0.01,
    )

    assert (
        verifier._inspect_packets(
            tmp_path / "video.mkv",
            None,
        )
        == payload
    )

    arguments = verifier._runner.run.call_args.args[1]

    assert "-show_entries" in arguments
    assert "-show_data_hash" in arguments


def test_packet_verification_pre_cancelled(verifier):

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verifier._verify_packets(
            {},
            {},
            1,
            2000,
            OutputProfile(),
            cancel_event=event,
        )


@pytest.mark.parametrize(
    "section",
    ["streams", "packets"],
)
def test_non_object_entry(verifier, payload, section):
    payload[section][0] = None

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)


@pytest.mark.parametrize(
    "duration",
    [None, True, 1.0],
)
def test_invalid_duration_type(verifier, payload, duration):
    payload["format"]["duration"] = duration

    with pytest.raises(MediaValidationError):
        verifier._validate_packet_structure(payload)
