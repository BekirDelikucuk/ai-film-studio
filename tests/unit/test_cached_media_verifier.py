"""Tests for standalone cached audiovisual verification."""

from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.complete_shot_verifier import (
    FFmpegCompleteShotVerifier,
)


@pytest.fixture
def environment(tmp_path, monkeypatch):

    root = tmp_path.resolve()

    path = root / "artifact.mkv"
    path.write_bytes(b"synthetic-media")

    decoder = Mock()

    verifier = FFmpegCompleteShotVerifier(
        root / "ffmpeg.exe",
        root / "ffprobe.exe",
        Mock(),
        Mock(),
        decoder,
    )

    digest = "SHA256:" + "a" * 64

    payload = {
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
                "sample_aspect_ratio": "1:1",
                "color_range": "tv",
                "extradata_hash": digest,
            },
            {
                "index": 1,
                "codec_type": "audio",
            },
        ],
        "packets": [
            {
                "stream_index": 0,
                "pts_time": "0.000",
                "data_hash": digest,
            },
            {
                "stream_index": 1,
                "pts_time": "0.000",
                "size": "8000",
            },
        ],
        "format": {
            "duration": "0.042",
        },
    }

    metadata = Mock()
    inspect = Mock(return_value=payload)

    def extract(source, output, cancel_event):

        output.write_bytes(b"synthetic-pcm")

    extract_mock = Mock(side_effect=extract)

    pcm = Mock(return_value=(2000, "b" * 64))

    monkeypatch.setattr(verifier, "_verify_metadata", metadata)

    monkeypatch.setattr(verifier, "_inspect_packets", inspect)

    monkeypatch.setattr(verifier, "_extract_audio", extract_mock)

    monkeypatch.setattr(verifier, "_pcm_signature", pcm)

    return {
        "root": root,
        "path": path,
        "verifier": verifier,
        "decoder": decoder,
        "metadata": metadata,
        "inspect": inspect,
        "extract": extract_mock,
        "pcm": pcm,
        "payload": payload,
        "profile": OutputProfile(),
    }


def validate(env, **updates):

    arguments = {
        "path": env["path"],
        "expected_frames": 1,
        "profile": env["profile"],
    }

    arguments.update(updates)

    env["verifier"].validate_cached(**arguments)


def assert_clean(env):

    assert not list(env["root"].glob(".cached-verify-*"))


def test_valid_cached_artifact(environment):

    env = environment

    validate(env)

    env["metadata"].assert_called_once_with(
        env["path"],
        1,
        env["profile"],
        None,
    )

    env["inspect"].assert_called_once_with(
        env["path"],
        None,
    )

    env["decoder"].validate.assert_called_once_with(
        env["path"],
        cancel_event=None,
    )

    env["pcm"].assert_called_once()

    assert_clean(env)


def test_source_artifact_preserved(environment):

    env = environment

    before = env["path"].read_bytes()

    validate(env)

    assert env["path"].read_bytes() == before


def test_exact_pcm_budget(environment):

    env = environment

    validate(env)

    arguments = env["pcm"].call_args.args

    assert arguments[1] == 2000
    assert arguments[2] is None

    assert_clean(env)


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, False, 1.0, "1", None, 1000000000],
)
def test_invalid_frame_budget(environment, frames):

    env = environment

    with pytest.raises(MediaValidationError):
        validate(
            env,
            expected_frames=frames,
        )

    env["metadata"].assert_not_called()


def test_invalid_profile(environment):

    with pytest.raises(MediaValidationError):
        validate(
            environment,
            profile=None,
        )


@pytest.mark.parametrize(
    "path",
    [
        None,
        "artifact.mkv",
        Path("relative.mkv"),
    ],
)
def test_invalid_path(environment, path):

    with pytest.raises(MediaValidationError):
        validate(
            environment,
            path=path,
        )


def test_missing_artifact(environment):

    env = environment

    env["path"].unlink()

    with pytest.raises(MediaValidationError):
        validate(env)


def test_unsupported_extension(environment):

    env = environment

    path = env["root"] / "artifact.mp4"

    path.write_bytes(b"synthetic")

    with pytest.raises(MediaValidationError):
        validate(env, path=path)


def test_directory_instead_of_artifact(environment):

    env = environment

    env["path"].unlink()
    env["path"].mkdir()

    with pytest.raises(MediaValidationError):
        validate(env)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sample_aspect_ratio", "4:3"),
        ("sample_aspect_ratio", None),
        ("color_range", "pc"),
        ("color_range", None),
        ("extradata_hash", "invalid"),
        ("extradata_hash", None),
    ],
)
def test_invalid_video_stream(environment, field, value):

    env = environment

    env["payload"]["streams"][0][field] = value

    with pytest.raises(MediaValidationError):
        validate(env)

    env["extract"].assert_not_called()


def test_unexpected_stream_count(environment):

    env = environment

    env["payload"]["streams"].append(
        {
            "index": 2,
            "codec_type": "subtitle",
        }
    )

    with pytest.raises(MediaValidationError):
        validate(env)


def test_missing_audio_stream(environment):

    env = environment

    env["payload"]["streams"].pop()

    with pytest.raises(MediaValidationError):
        validate(env)


def test_missing_video_packets(environment):

    env = environment

    env["payload"]["packets"].pop(0)

    with pytest.raises(MediaValidationError):
        validate(env)


def test_extra_video_packet(environment):

    env = environment

    packet = dict(env["payload"]["packets"][0])

    env["payload"]["packets"].append(packet)

    with pytest.raises(MediaValidationError):
        validate(env)


@pytest.mark.parametrize(
    "value",
    [
        "invalid",
        None,
        "",
        "SHA256:" + "g" * 64,
    ],
)
def test_invalid_video_packet_hash(environment, value):

    env = environment

    env["payload"]["packets"][0]["data_hash"] = value

    with pytest.raises(MediaValidationError):
        validate(env)


@pytest.mark.parametrize(
    "value",
    ["0.001", "-0.001", "invalid", "1/0", None],
)
def test_invalid_video_pts(environment, value):

    env = environment

    env["payload"]["packets"][0]["pts_time"] = value

    with pytest.raises(MediaValidationError):
        validate(env)


def test_missing_packet_timestamp(environment):

    env = environment

    del env["payload"]["packets"][0]["pts_time"]

    with pytest.raises(MediaValidationError):
        validate(env)


@pytest.mark.parametrize(
    "size",
    ["0", "-4", "7999", "7996", "8004", "invalid"],
)
def test_invalid_pcm_packet_size(environment, size):

    env = environment

    env["payload"]["packets"][1]["size"] = size

    with pytest.raises(MediaValidationError):
        validate(env)


def test_missing_audio_packets(environment):

    env = environment

    env["payload"]["packets"].pop()

    with pytest.raises(MediaValidationError):
        validate(env)


def test_nonzero_audio_start(environment):

    env = environment

    env["payload"]["packets"][1]["pts_time"] = "0.002"

    with pytest.raises(MediaValidationError):
        validate(env)


@pytest.mark.parametrize(
    "duration",
    ["0.100", "0", "invalid", "1/0"],
)
def test_invalid_container_duration(environment, duration):

    env = environment

    env["payload"]["format"]["duration"] = duration

    with pytest.raises(MediaValidationError):
        validate(env)


@pytest.mark.parametrize(
    "stage",
    ["metadata", "inspect", "extract", "pcm"],
)
@pytest.mark.parametrize(
    "exception",
    [
        MediaValidationError,
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_validation_failures_propagate(environment, stage, exception):

    env = environment

    env[stage].side_effect = exception("Synthetic verification failure.")

    with pytest.raises(exception):
        validate(env)

    env["decoder"].validate.assert_not_called()

    assert_clean(env)


@pytest.mark.parametrize(
    "exception",
    [
        MediaValidationError,
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_decoder_failures_propagate(environment, exception):

    env = environment

    env["decoder"].validate.side_effect = exception("Synthetic decoder failure.")

    with pytest.raises(exception):
        validate(env)

    assert_clean(env)


def test_extract_filesystem_failure(environment):

    env = environment

    env["extract"].side_effect = OSError("Synthetic filesystem failure.")

    with pytest.raises(MediaValidationError):
        validate(env)

    assert_clean(env)


def test_pre_cancelled_verification(environment):

    env = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        validate(
            env,
            cancel_event=event,
        )

    env["metadata"].assert_not_called()


def test_cancel_after_pcm_verification(environment):

    env = environment

    event = Event()

    def pcm(*args):

        event.set()

        return 2000, "b" * 64

    env["pcm"].side_effect = pcm

    with pytest.raises(ProcessCancelledError):
        validate(
            env,
            cancel_event=event,
        )

    env["decoder"].validate.assert_not_called()

    assert_clean(env)


def test_cancel_after_decoder(environment):

    env = environment

    event = Event()

    def decode(*args, **kwargs):

        event.set()

    env["decoder"].validate.side_effect = decode

    with pytest.raises(ProcessCancelledError):
        validate(
            env,
            cancel_event=event,
        )

    assert_clean(env)
