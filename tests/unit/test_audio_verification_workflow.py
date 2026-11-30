"""Unit tests for AAC verification workflows and media parsing."""

import json
import wave
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.media import (
    MediaMetadata,
    StreamMetadata,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.audio_composition_verifier import (
    FFmpegAudioCompositionVerifier,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult


def make_payload(samples=2000):

    count = 1 + (samples + 1023) // 1024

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

    return {
        "streams": [stream],
        "packets": packets,
    }


def write_pcm(
    path,
    *,
    samples=2000,
    rate=48000,
    channels=2,
    width=2,
):

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(rate)

        audio.writeframes(bytes(samples * channels * width))


def process_result(
    executable,
    arguments,
    *,
    stdout="",
    stderr="",
    returncode=0,
):

    return ProcessResult(
        (str(executable), *arguments),
        returncode,
        stdout,
        stderr,
        0.01,
    )


@pytest.fixture
def environment(tmp_path):

    ffmpeg = tmp_path / "ffmpeg.exe"
    ffprobe = tmp_path / "ffprobe.exe"

    source = tmp_path / "composed audio.mp4"
    source.write_bytes(b"encoded AAC")

    runner = Mock()
    probe = Mock()

    stream = StreamMetadata(
        index=0,
        codec_type="audio",
        codec_name="aac",
        sample_rate=48000,
        channels=2,
        channel_layout="stereo",
        time_base=Fraction(1, 48000),
        duration_ts=2000,
        start_time=Decimal("0"),
    )

    metadata = MediaMetadata(
        path=source,
        format_names=("mov", "mp4", "m4a"),
        streams=(stream,),
    )

    probe.inspect.return_value = metadata

    payload = make_payload()

    events = []

    def run(executable, arguments, **kwargs):

        if executable == ffprobe:
            events.append("inspect")

            return process_result(
                executable,
                arguments,
                stdout=json.dumps(payload),
            )

        if executable == ffmpeg:
            events.append("decode")

            write_pcm(Path(arguments[-1]))

            return process_result(
                executable,
                arguments,
            )

        raise AssertionError("Unexpected executable.")

    runner.run.side_effect = run

    verifier = FFmpegAudioCompositionVerifier(
        ffmpeg,
        ffprobe,
        runner,
        probe,
    )

    return {
        "verifier": verifier,
        "runner": runner,
        "probe": probe,
        "source": source,
        "stream": stream,
        "metadata": metadata,
        "payload": payload,
        "events": events,
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
    }


def verify(env, event=None):

    env["verifier"].verify(
        env["source"],
        expected_samples=2000,
        profile=OutputProfile(),
        cancel_event=event,
    )


def assert_clean(env):

    assert not list(env["source"].parent.glob(".audio-verify-*"))


def test_successful_verification(environment):

    env = environment

    verify(env)

    assert env["events"] == [
        "inspect",
        "decode",
    ]

    assert env["runner"].run.call_count == 2
    assert env["probe"].inspect.call_count == 1

    assert env["source"].read_bytes() == b"encoded AAC"

    assert_clean(env)


def test_safe_verification_arguments(environment):

    env = environment

    verify(env)

    calls = env["runner"].run.call_args_list

    probe_args = calls[0].args[1]
    decode_args = calls[1].args[1]

    for arguments in (probe_args, decode_args):
        assert arguments[arguments.index("-protocol_whitelist") + 1] == "file"

        assert arguments[arguments.index("-format_whitelist") + 1] == "mov"

    assert "-show_packets" in probe_args
    assert "-show_streams" in probe_args

    assert "-n" in decode_args
    assert "-xerror" in decode_args

    assert decode_args[decode_args.index("-c:a") + 1] == "pcm_s16le"

    for option in ("-af", "-ar", "-ac", "-t", "-shortest", "-y"):
        assert option not in decode_args


@pytest.mark.parametrize(
    "kind",
    ["relative", "missing", "directory", "extension"],
)
def test_invalid_source_path(environment, kind):

    env = environment
    root = env["source"].parent

    if kind == "relative":
        path = Path("relative.mp4")

    elif kind == "missing":
        path = root / "missing.mp4"

    elif kind == "directory":
        path = root / "directory.mp4"
        path.mkdir()

    else:
        path = root / "wrong.wav"
        path.write_bytes(b"wrong")

    with pytest.raises(MediaValidationError):
        env["verifier"].verify(
            path,
            expected_samples=2000,
            profile=OutputProfile(),
        )

    env["probe"].inspect.assert_not_called()
    env["runner"].run.assert_not_called()


@pytest.mark.parametrize(
    "kind",
    [
        "wrong-container",
        "no-streams",
        "video-only",
        "audio-and-video",
        "two-audio-streams",
    ],
)
def test_invalid_container(environment, kind):

    env = environment

    video = StreamMetadata(
        index=1,
        codec_type="video",
        codec_name="h264",
    )

    metadata = env["metadata"]

    if kind == "wrong-container":
        metadata = replace(
            metadata,
            format_names=("matroska",),
        )

    elif kind == "no-streams":
        metadata = replace(
            metadata,
            streams=(),
        )

    elif kind == "video-only":
        metadata = replace(
            metadata,
            streams=(video,),
        )

    elif kind == "audio-and-video":
        metadata = replace(
            metadata,
            streams=(env["stream"], video),
        )

    else:
        metadata = replace(
            metadata,
            streams=(
                env["stream"],
                replace(env["stream"], index=1),
            ),
        )

    env["probe"].inspect.return_value = metadata

    with pytest.raises(MediaValidationError):
        verify(env)

    env["runner"].run.assert_not_called()
    assert_clean(env)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "mp3"),
        ("sample_rate", 44100),
        ("channels", 1),
        ("channel_layout", "mono"),
        ("channel_layout", None),
        ("time_base", Fraction(1, 1000)),
        ("duration_ts", 1999),
        ("duration_ts", 2001),
        ("duration_ts", None),
        ("start_time", Decimal("0.01")),
        ("start_time", None),
    ],
)
def test_invalid_stream_profile(
    environment,
    field,
    value,
):

    env = environment

    stream = replace(
        env["stream"],
        **{field: value},
    )

    env["probe"].inspect.return_value = replace(
        env["metadata"],
        streams=(stream,),
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    env["runner"].run.assert_not_called()
    assert_clean(env)


def test_valid_probe_json(environment):

    env = environment

    stream, packets = env["verifier"]._inspect_audio(
        env["source"],
        None,
    )

    assert stream == env["payload"]["streams"][0]
    assert packets == env["payload"]["packets"]


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "invalid JSON",
        "{",
        "null",
        "[]",
        "123",
        '"string"',
        "{}",
        '{"streams": null, "packets": []}',
        '{"streams": [], "packets": [{}]}',
        '{"streams": [{}], "packets": []}',
        '{"streams": [{}, {}], "packets": [{}]}',
        '{"streams": [null], "packets": [{}]}',
        '{"streams": "audio", "packets": [{}]}',
        '{"streams": [{}], "packets": null}',
        '{"streams": [{}], "packets": {}}',
        '{"streams": [{}], "packets": [null]}',
        '{"streams": [{}], "packets": [123]}',
        '{"streams": [{}], "packets": [[]]}',
        '{"streams": [{}], "packets": ["packet"]}',
        '{"streams": [{}], "packets": [{}], "x": NaN}',
        '{"streams": [{}], "packets": [{}], "x": Infinity}',
        '{"streams": [{}], "packets": [{}], "x": -Infinity}',
        '{"streams": [{}], "streams": [{}], "packets": [{}]}',
        '{"streams": [{"index": 0, "index": 1}], "packets": [{}]}',
        '{"streams": [{}], "packets": [{"pts": 0, "pts": 1}]}',
    ],
)
def test_invalid_probe_json(environment, raw):

    env = environment

    env["runner"].run.side_effect = None

    env["runner"].run.return_value = process_result(
        env["ffprobe"],
        (),
        stdout=raw,
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    assert env["runner"].run.call_count == 1
    assert_clean(env)


def test_deeply_nested_json_rejected(environment):

    env = environment

    env["runner"].run.side_effect = None

    env["runner"].run.return_value = process_result(
        env["ffprobe"],
        (),
        stdout="[" * 2000 + "]" * 2000,
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    assert_clean(env)


def test_invalid_timeline_prevents_decode(environment):

    env = environment

    env["payload"]["packets"][1]["pts"] = 1

    with pytest.raises(MediaValidationError):
        verify(env)

    assert env["events"] == ["inspect"]
    assert_clean(env)


@pytest.mark.parametrize(
    ("rate", "channels", "width", "samples"),
    [
        (44100, 2, 2, 2000),
        (48000, 1, 2, 2000),
        (48000, 2, 1, 2000),
        (48000, 2, 2, 1999),
        (48000, 2, 2, 2001),
        (48000, 2, 2, 0),
    ],
)
def test_invalid_decoded_pcm(
    environment,
    rate,
    channels,
    width,
    samples,
):

    env = environment

    original_run = env["runner"].run.side_effect

    def run(executable, arguments, **kwargs):

        if executable == env["ffprobe"]:
            return original_run(
                executable,
                arguments,
                **kwargs,
            )

        write_pcm(
            Path(arguments[-1]),
            rate=rate,
            channels=channels,
            width=width,
            samples=samples,
        )

        return process_result(
            executable,
            arguments,
        )

    env["runner"].run.side_effect = run

    with pytest.raises(MediaValidationError):
        verify(env)

    assert_clean(env)


@pytest.mark.parametrize(
    "kind",
    ["corrupt", "missing", "truncated"],
)
def test_invalid_decoded_file(environment, kind):

    env = environment

    original_run = env["runner"].run.side_effect

    def run(executable, arguments, **kwargs):

        if executable == env["ffprobe"]:
            return original_run(
                executable,
                arguments,
                **kwargs,
            )

        target = Path(arguments[-1])

        if kind == "corrupt":
            target.write_bytes(b"not WAV")

        elif kind == "truncated":
            write_pcm(target)
            target.write_bytes(target.read_bytes()[:-4])

        return process_result(
            executable,
            arguments,
        )

    env["runner"].run.side_effect = run

    with pytest.raises(MediaValidationError):
        verify(env)

    assert_clean(env)


def test_multichunk_pcm_validation(
    environment,
    tmp_path,
):

    path = tmp_path / "large.wav"

    write_pcm(path, samples=140000)

    environment["verifier"]._validate_decoded_pcm(
        path,
        140000,
        None,
    )


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ProcessExecutionError, MediaValidationError),
        (ProcessTimeoutError, ProcessTimeoutError),
        (ProcessCancelledError, ProcessCancelledError),
    ],
)
@pytest.mark.parametrize("stage", ["probe", "decode"])
def test_process_failure(
    environment,
    error,
    expected,
    stage,
):

    env = environment

    original_run = env["runner"].run.side_effect

    def run(executable, arguments, **kwargs):

        if (stage == "probe" and executable == env["ffprobe"]) or (
            stage == "decode" and executable == env["ffmpeg"]
        ):
            raise error("Process failure.")

        return original_run(
            executable,
            arguments,
            **kwargs,
        )

    env["runner"].run.side_effect = run

    with pytest.raises(expected):
        verify(env)

    assert_clean(env)


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [
        (1, ""),
        (0, "Unexpected diagnostic"),
        (1, "Process failure"),
    ],
)
@pytest.mark.parametrize("stage", ["probe", "decode"])
def test_process_diagnostics(
    environment,
    returncode,
    stderr,
    stage,
):

    env = environment

    original_run = env["runner"].run.side_effect

    def run(executable, arguments, **kwargs):

        if (stage == "probe" and executable == env["ffprobe"]) or (
            stage == "decode" and executable == env["ffmpeg"]
        ):
            return process_result(
                executable,
                arguments,
                returncode=returncode,
                stderr=stderr,
            )

        return original_run(
            executable,
            arguments,
            **kwargs,
        )

    env["runner"].run.side_effect = run

    with pytest.raises(MediaValidationError):
        verify(env)

    assert_clean(env)


def test_pre_cancelled(environment):

    env = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verify(env, event)

    env["probe"].inspect.assert_not_called()
    env["runner"].run.assert_not_called()


@pytest.mark.parametrize("stage", ["probe", "decode"])
def test_cancel_during_process(environment, stage):

    env = environment

    event = Event()

    original_run = env["runner"].run.side_effect

    def run(executable, arguments, **kwargs):

        result = original_run(
            executable,
            arguments,
            **kwargs,
        )

        if (stage == "probe" and executable == env["ffprobe"]) or (
            stage == "decode" and executable == env["ffmpeg"]
        ):
            event.set()

        return result

    env["runner"].run.side_effect = run

    with pytest.raises(ProcessCancelledError):
        verify(env, event)

    assert_clean(env)


def test_cancelled_pcm_validation(
    environment,
    tmp_path,
):

    path = tmp_path / "decoded.wav"

    write_pcm(path)

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        environment["verifier"]._validate_decoded_pcm(
            path,
            2000,
            event,
        )


def test_timeout_and_event_propagation(environment):

    env = environment

    event = Event()

    verify(env, event)

    for call in env["runner"].run.call_args_list:
        assert call.kwargs["timeout"] == 120.0
        assert call.kwargs["cancel_event"] is event

    assert env["probe"].inspect.call_args.kwargs["cancel_event"] is event


def test_workspace_creation_failure(
    environment,
    monkeypatch,
):

    env = environment

    monkeypatch.setattr(
        "ai_film_studio.infrastructure.audio_composition_verifier.TemporaryDirectory",
        Mock(side_effect=OSError("Temporary workspace unavailable.")),
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    assert_clean(env)
