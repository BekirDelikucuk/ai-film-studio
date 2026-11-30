"""Unit tests for exact AAC presentation timeline validation."""

from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.audio_composition_verifier import (
    MAX_PCM_BYTES,
    FFmpegAudioCompositionVerifier,
)


@pytest.fixture
def verifier():
    return FFmpegAudioCompositionVerifier(
        Path("ffmpeg.exe"),
        Path("ffprobe.exe"),
        Mock(),
        Mock(),
    )


def make_timeline(samples=2000):

    stream = {
        "index": 0,
        "codec_type": "audio",
        "codec_name": "aac",
        "profile": "LC",
        "sample_rate": "48000",
        "channels": 2,
        "channel_layout": "stereo",
        "time_base": "1/48000",
        "start_pts": 0,
        "duration_ts": samples,
    }

    count = 1 + (samples + 1023) // 1024

    packets = [
        {
            "stream_index": 0,
            "pts": (index - 1) * 1024,
            "dts": (index - 1) * 1024,
            "duration": 1024,
        }
        for index in range(count)
    ]

    packets[0]["side_data_list"] = [
        {
            "side_data_type": "Skip Samples",
            "skip_samples": 1024,
            "discard_padding": 0,
        }
    ]

    padding = (-samples) % 1024

    if padding:
        packets[-1]["side_data_list"] = [
            {
                "side_data_type": "Skip Samples",
                "skip_samples": 0,
                "discard_padding": padding,
            }
        ]

    return stream, packets


def validate(
    verifier,
    stream,
    packets,
    samples=2000,
    event=None,
):
    verifier._validate_timeline(
        stream,
        packets,
        samples,
        OutputProfile(),
        event,
    )


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 24, 128, 256, 360, 1440, 1680, 14400],
)
def test_valid_timeline(verifier, frames):

    samples = frames * 2000

    stream, packets = make_timeline(samples)

    validate(
        verifier,
        stream,
        packets,
        samples,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_type", "video"),
        ("codec_name", "mp3"),
        ("profile", "HE-AAC"),
        ("sample_rate", "44100"),
        ("channels", 1),
        ("channel_layout", "mono"),
        ("time_base", "1/1000"),
        ("start_pts", 1),
        ("start_pts", -1024),
        ("duration_ts", 1999),
        ("duration_ts", 2001),
        ("sample_rate", True),
        ("duration_ts", 2000.0),
        ("index", None),
    ],
)
def test_invalid_stream_metadata(
    verifier,
    field,
    value,
):

    stream, packets = make_timeline()

    stream[field] = value

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "field",
    [
        "codec_type",
        "codec_name",
        "profile",
        "sample_rate",
        "channels",
        "channel_layout",
        "time_base",
        "start_pts",
        "duration_ts",
        "index",
    ],
)
def test_missing_stream_metadata(verifier, field):

    stream, packets = make_timeline()

    del stream[field]

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "kind",
    ["empty", "missing", "extra", "duplicate", "reverse"],
)
def test_invalid_packet_sequence(verifier, kind):

    stream, packets = make_timeline()

    if kind == "empty":
        packets.clear()

    elif kind == "missing":
        packets.pop()

    elif kind == "extra":
        packets.append(packets[-1].copy())

    elif kind == "duplicate":
        packets[1] = packets[0].copy()

    else:
        packets.reverse()

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    ("index", "field", "value"),
    [
        (0, "pts", 0),
        (0, "dts", -1023),
        (1, "pts", 1),
        (1, "dts", 1),
        (2, "pts", 1023),
        (2, "dts", 1025),
        (1, "duration", 0),
        (1, "duration", -1024),
        (1, "duration", 1023),
        (1, "duration", 1025),
        (2, "duration", 976),
        (1, "stream_index", 1),
        (1, "stream_index", True),
        (1, "pts", None),
        (1, "duration", 1024.0),
    ],
)
def test_invalid_packet_metadata(
    verifier,
    index,
    field,
    value,
):

    stream, packets = make_timeline()

    packets[index][field] = value

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "field",
    ["stream_index", "pts", "dts", "duration"],
)
def test_missing_packet_metadata(verifier, field):

    stream, packets = make_timeline()

    del packets[1][field]

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "value",
    [0, 1, 1023, 1025, -1, None, True, 1024.0],
)
def test_invalid_priming_value(verifier, value):

    stream, packets = make_timeline()

    packets[0]["side_data_list"][0]["skip_samples"] = value

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "value",
    [0, 1, 47, 49, 1024, -1, None, True, 48.0],
)
def test_invalid_padding_value(verifier, value):

    stream, packets = make_timeline()

    packets[-1]["side_data_list"][0]["discard_padding"] = value

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_missing_priming(verifier):

    stream, packets = make_timeline()

    del packets[0]["side_data_list"]

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_missing_padding(verifier):

    stream, packets = make_timeline()

    del packets[-1]["side_data_list"]

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_priming_wrong_location(verifier):

    stream, packets = make_timeline()

    packets[1]["side_data_list"] = packets[0].pop("side_data_list")

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_padding_wrong_location(verifier):

    stream, packets = make_timeline()

    packets[1]["side_data_list"] = packets[-1].pop("side_data_list")

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_duplicate_priming(verifier):

    stream, packets = make_timeline()

    records = packets[0]["side_data_list"]

    records.append(records[0].copy())

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_duplicate_padding(verifier):

    stream, packets = make_timeline()

    records = packets[-1]["side_data_list"]

    records.append(records[0].copy())

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_combined_skip_and_discard(verifier):

    stream, packets = make_timeline()

    packets[0]["side_data_list"][0]["discard_padding"] = 48

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_unexpected_padding_on_aligned_audio(verifier):

    samples = 256000

    stream, packets = make_timeline(samples)

    packets[-1]["side_data_list"] = [
        {
            "side_data_type": "Skip Samples",
            "skip_samples": 0,
            "discard_padding": 1,
        }
    ]

    with pytest.raises(MediaValidationError):
        validate(
            verifier,
            stream,
            packets,
            samples,
        )


@pytest.mark.parametrize(
    "value",
    [None, {}, "invalid", 123, True],
)
def test_invalid_side_data_container(verifier, value):

    stream, packets = make_timeline()

    packets[1]["side_data_list"] = value

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "value",
    [None, "invalid", 123, True, []],
)
def test_invalid_side_data_record(verifier, value):

    stream, packets = make_timeline()

    packets[1]["side_data_list"] = [value]

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_unknown_trimming_metadata_type(verifier):

    stream, packets = make_timeline()

    packets[0]["side_data_list"][0]["side_data_type"] = "Unknown"

    with pytest.raises(MediaValidationError):
        validate(verifier, stream, packets)


def test_unrelated_side_data_allowed(verifier):

    stream, packets = make_timeline()

    packets[1]["side_data_list"] = [
        {
            "side_data_type": "Other metadata",
        }
    ]

    validate(verifier, stream, packets)


@pytest.mark.parametrize(
    "samples",
    [0, -2000, 1, 1999, 2001, True, 2000.0, "2000", None],
)
def test_invalid_sample_budget(verifier, samples):

    with pytest.raises(MediaValidationError):
        verifier._validate_sample_budget(samples)


def test_maximum_sample_budget(verifier):

    frames = MAX_PCM_BYTES // 8000

    verifier._validate_sample_budget(frames * 2000)


def test_oversized_sample_budget(verifier):

    frames = MAX_PCM_BYTES // 8000 + 1

    with pytest.raises(
        MediaValidationError,
        match="WAV size limit",
    ):
        verifier._validate_sample_budget(frames * 2000)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (-1024, -1024),
        (1024, 1024),
        ("0", 0),
        ("-1024", -1024),
        ("48000", 48000),
    ],
)
def test_integer_metadata(verifier, value, expected):

    assert verifier._integer(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        False,
        1.0,
        "",
        "N/A",
        "1.0",
        "1e3",
        "+1",
        " 1",
        "1 ",
        "NaN",
        "Infinity",
        "???",
        [],
        {},
        "9" * 5000,
    ],
)
def test_invalid_integer_metadata(verifier, value):

    with pytest.raises(MediaValidationError):
        verifier._integer(value)


def test_cancelled_timeline_validation(verifier):

    event = Event()
    event.set()

    stream, packets = make_timeline()

    with pytest.raises(ProcessCancelledError):
        validate(
            verifier,
            stream,
            packets,
            event=event,
        )
