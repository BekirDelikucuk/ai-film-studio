"""Strict JSON, frame hash and process execution tests."""

import json
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)

HASH_A = "a" * 64
HASH_B = "b" * 64


@pytest.fixture
def environment(tmp_path):

    runner = Mock()

    verifier = FFmpegVideoCompositionVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        runner,
        Mock(),
        Mock(),
    )

    return verifier, runner, tmp_path


def set_result(runner, stdout="", stderr="", returncode=0):

    runner.run.return_value = ProcessResult(
        ("ffmpeg",),
        returncode,
        stdout,
        stderr,
        0.01,
    )


def valid_payload():

    return {
        "streams": [
            {
                "codec_name": "h264",
                "time_base": "1/24000",
                "nb_read_frames": "1",
            }
        ],
        "packets": [
            {
                "pts": 0,
                "dts": 0,
                "duration": 1000,
            }
        ],
    }


def test_valid_probe_json(environment):

    verifier, runner, root = environment

    payload = valid_payload()

    set_result(
        runner,
        stdout=json.dumps(payload),
    )

    stream, packets = verifier._inspect_video(
        root / "video.mp4",
        None,
    )

    assert stream == payload["streams"][0]
    assert packets == payload["packets"]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        123,
        "invalid",
        {},
        {"streams": []},
        {"streams": [{}], "packets": []},
        {"streams": None, "packets": [{}]},
        {"streams": {}, "packets": [{}]},
        {"streams": [None], "packets": [{}]},
        {"streams": [{}], "packets": None},
        {"streams": [{}], "packets": {}},
        {"streams": [{}], "packets": [None]},
        {"streams": [{}], "packets": [123]},
        {"streams": [{}], "packets": ["bad"]},
        {"streams": [{}, {}], "packets": [{}]},
    ],
)
def test_invalid_probe_structure(environment, payload):
    verifier, runner, root = environment

    set_result(
        runner,
        stdout=json.dumps(payload),
    )

    with pytest.raises(MediaValidationError):
        verifier._inspect_video(
            root / "video.mp4",
            None,
        )


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "{",
        "invalid-json",
        '{"streams": NaN}',
        '{"streams": Infinity}',
        '{"streams": -Infinity}',
        '{"streams": [], "streams": [{}]}',
        ('{"streams":[{}],"packets":[{"pts":0,"pts":1}]}'),
    ],
)
def test_malformed_or_ambiguous_json(environment, raw):
    verifier, runner, root = environment

    set_result(runner, stdout=raw)

    with pytest.raises(MediaValidationError):
        verifier._inspect_video(
            root / "video.mp4",
            None,
        )


@pytest.mark.parametrize(
    ("suffix", "container"),
    [
        (".mkv", "matroska"),
        (".mp4", "mov"),
    ],
)
def test_safe_probe_arguments(environment, suffix, container):
    verifier, runner, root = environment

    set_result(
        runner,
        stdout=json.dumps(valid_payload()),
    )

    event = Event()

    verifier._inspect_video(
        root / f"video{suffix}",
        event,
    )

    call = runner.run.call_args
    arguments = call.args[1]

    assert arguments[arguments.index("-protocol_whitelist") + 1] == "file"

    assert arguments[arguments.index("-format_whitelist") + 1] == container

    assert "-count_frames" in arguments
    assert "-show_packets" in arguments
    assert "-show_entries" in arguments

    assert arguments[arguments.index("-select_streams") + 1] == "v:0"

    assert call.kwargs["cancel_event"] is event
    assert call.kwargs["timeout"] == 120.0


def frame_line(digest, pts=0):

    return f"0, {pts}, {pts}, 1, 3110400, {digest}"


def test_valid_frame_hash_records(environment):

    verifier, runner, root = environment

    raw = "\n".join(
        [
            "#format: frame checksums",
            "#hash: SHA256",
            "",
            frame_line(HASH_A.upper()),
            frame_line(HASH_B, pts=1),
        ]
    )

    set_result(runner, stdout=raw)

    hashes = verifier._decoded_frame_hashes(
        root / "video.mp4",
        None,
    )

    assert hashes == [HASH_A, HASH_B]


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "\n",
        "#format: frame checksums\n",
        "invalid",
        "0,0,0,1",
        frame_line("a" * 63),
        frame_line("a" * 65),
        frame_line("z" * 64),
        frame_line(""),
        frame_line(HASH_A) + ",extra",
        frame_line(HASH_A) + "\ninvalid",
    ],
)
def test_invalid_frame_hash_records(environment, raw):
    verifier, runner, root = environment

    set_result(runner, stdout=raw)

    with pytest.raises(MediaValidationError):
        verifier._decoded_frame_hashes(
            root / "video.mp4",
            None,
        )


def test_frame_hash_command_arguments(environment):

    verifier, runner, root = environment

    set_result(
        runner,
        stdout=frame_line(HASH_A),
    )

    event = Event()

    verifier._decoded_frame_hashes(
        root / "video.mkv",
        event,
    )

    call = runner.run.call_args
    arguments = call.args[1]

    expected = {
        "-protocol_whitelist": "file",
        "-format_whitelist": "matroska",
        "-fps_mode": "passthrough",
        "-pix_fmt": "yuv420p",
        "-c:v": "rawvideo",
        "-threads:v": "1",
        "-f": "framehash",
        "-hash": "sha256",
    }

    for option, value in expected.items():
        assert arguments[arguments.index(option) + 1] == value

    assert "-xerror" in arguments
    assert "-an" in arguments

    assert arguments[-1] == "-"
    assert call.kwargs["cancel_event"] is event


@pytest.mark.parametrize(
    ("exception", "expected"),
    [
        (ProcessExecutionError, MediaValidationError),
        (ProcessTimeoutError, ProcessTimeoutError),
        (ProcessCancelledError, ProcessCancelledError),
    ],
)
def test_process_exception_propagation(environment, exception, expected):
    verifier, runner, root = environment

    runner.run.side_effect = exception("Test process failure.")

    with pytest.raises(expected):
        verifier._inspect_video(
            root / "video.mp4",
            None,
        )


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [
        (1, ""),
        (0, "Unexpected diagnostic"),
        (1, "Execution failed"),
    ],
)
def test_process_result_rejection(environment, returncode, stderr):
    verifier, runner, root = environment

    set_result(
        runner,
        returncode=returncode,
        stderr=stderr,
    )

    with pytest.raises(MediaValidationError):
        verifier._inspect_video(
            root / "video.mp4",
            None,
        )


def test_probe_pre_cancelled(environment):

    verifier, runner, root = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verifier._inspect_video(
            root / "video.mp4",
            event,
        )

    runner.run.assert_not_called()


def test_cancel_after_process(environment):

    verifier, runner, root = environment

    event = Event()

    def cancel(*args, **kwargs):

        event.set()

        return ProcessResult(
            ("ffprobe",),
            0,
            json.dumps(valid_payload()),
            "",
            0.01,
        )

    runner.run.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        verifier._inspect_video(
            root / "video.mp4",
            event,
        )


def test_probe_packet_loop_cancelled(environment):

    verifier, runner, root = environment

    set_result(
        runner,
        stdout=json.dumps(valid_payload()),
    )

    event = Mock(spec=Event)

    event.is_set.side_effect = [
        False,
        False,
        True,
    ]

    with pytest.raises(ProcessCancelledError):
        verifier._inspect_video(
            root / "video.mp4",
            event,
        )


def test_frame_hash_loop_cancelled(environment):

    verifier, runner, root = environment

    set_result(
        runner,
        stdout=(frame_line(HASH_A) + "\n" + frame_line(HASH_B, 1)),
    )

    event = Mock(spec=Event)

    event.is_set.side_effect = [
        False,
        False,
        False,
        True,
    ]

    with pytest.raises(ProcessCancelledError):
        verifier._decoded_frame_hashes(
            root / "video.mp4",
            event,
        )


def test_integer_conversion_limit(environment):

    verifier = environment[0]

    with pytest.raises(MediaValidationError):
        verifier._integer("9" * 5000)
