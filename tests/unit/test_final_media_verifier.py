"""Unit tests for final audiovisual verification."""

import json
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
from ai_film_studio.infrastructure.final_media_verifier import (
    MAX_PCM_BYTES,
    FFmpegFinalMediaVerifier,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult

HASH_A = "SHA256:" + "a" * 64
HASH_B = "SHA256:" + "b" * 64

FRAMES = 1
SAMPLES = 2000


@pytest.fixture
def environment(tmp_path):

    root = tmp_path.resolve()

    video_path = root / "video.mp4"
    audio_path = root / "audio.mp4"
    final_path = root / "final.mp4"

    for path in (
        video_path,
        audio_path,
        final_path,
    ):
        path.write_bytes(b"synthetic-media")

    video = StreamMetadata(
        index=0,
        codec_type="video",
        codec_name="h264",
        width=1920,
        height=1080,
        pixel_format="yuv420p",
        average_frame_rate=Fraction(24),
        counted_frame_count=FRAMES,
        time_base=Fraction(1, 24000),
        duration_ts=1000,
        start_time=Decimal("0"),
    )

    audio = StreamMetadata(
        index=0,
        codec_type="audio",
        codec_name="aac",
        sample_rate=48000,
        channels=2,
        channel_layout="stereo",
        time_base=Fraction(1, 48000),
        duration_ts=SAMPLES,
        start_time=Decimal("0"),
    )

    metadata = {
        video_path: MediaMetadata(
            path=video_path,
            format_names=("mov", "mp4"),
            streams=(video,),
        ),
        audio_path: MediaMetadata(
            path=audio_path,
            format_names=("mov", "mp4"),
            streams=(audio,),
        ),
        final_path: MediaMetadata(
            path=final_path,
            format_names=("mov", "mp4"),
            streams=(
                video,
                replace(audio, index=1),
            ),
        ),
    }

    runner = Mock()
    probe = Mock()
    decoder = Mock()

    video_validator = Mock()
    audio_validator = Mock()

    probe.inspect.side_effect = lambda path, **kwargs: metadata[path]

    verifier = FFmpegFinalMediaVerifier(
        root / "ffprobe.exe",
        runner,
        probe,
        decoder,
        video_validator,
        audio_validator,
    )

    return {
        "verifier": verifier,
        "runner": runner,
        "probe": probe,
        "decoder": decoder,
        "video_validator": video_validator,
        "audio_validator": audio_validator,
        "video_path": video_path,
        "audio_path": audio_path,
        "final_path": final_path,
        "video": video,
        "audio": audio,
        "metadata": metadata,
    }


def validate_sources(env, event=None):

    env["verifier"].validate_sources(
        env["video_path"],
        env["audio_path"],
        expected_frames=FRAMES,
        profile=OutputProfile(),
        cancel_event=event,
    )


def verify(env, event=None):

    env["verifier"].verify(
        env["video_path"],
        env["audio_path"],
        env["final_path"],
        expected_frames=FRAMES,
        profile=OutputProfile(),
        cancel_event=event,
    )


def packet_payload(selector, index):

    is_video = selector == "v:0"

    count = 1 if is_video else 3
    duration = 1000 if is_video else 1024

    stream = {
        "index": index,
        "codec_name": ("h264" if is_video else "aac"),
        "time_base": ("1/24000" if is_video else "1/48000"),
        "extradata_hash": HASH_A,
    }

    packets = []

    for number in range(count):
        pts = number * duration if is_video else (number - 1) * duration

        packets.append(
            {
                "stream_index": index,
                "pts": pts,
                "dts": pts,
                "duration": duration,
                "size": "100",
                "data_hash": HASH_B,
            }
        )

    return {
        "streams": [stream],
        "packets": packets,
    }


def install_packet_runner(
    env,
    *,
    mutate=None,
):

    def run(executable, arguments, **kwargs):

        selector = arguments[arguments.index("-select_streams") + 1]

        path = Path(arguments[-1])

        final = path == env["final_path"]

        index = 1 if final and selector == "a:0" else 0

        payload = packet_payload(
            selector,
            index,
        )

        if final and mutate is not None:
            mutate(selector, payload)

        return ProcessResult(
            (str(executable), *arguments),
            0,
            json.dumps(payload),
            "",
            0.01,
        )

    env["runner"].run.side_effect = run


def test_valid_sources(environment):

    env = environment

    validate_sources(env)

    assert env["video_validator"].validate_track.call_args.kwargs["expected_frames"] == FRAMES

    assert env["audio_validator"].validate_track.call_args.kwargs["expected_samples"] == SAMPLES

    env["decoder"].validate.assert_not_called()


def test_successful_final_verification(environment):

    env = environment

    install_packet_runner(env)

    validate_sources(env)
    verify(env)

    assert env["runner"].run.call_count == 4

    env["decoder"].validate.assert_called_once_with(
        env["final_path"],
        cancel_event=None,
    )


def test_context_propagation(environment):

    env = environment

    event = Event()

    install_packet_runner(env)

    validate_sources(env, event)
    verify(env, event)

    for validator in (
        env["video_validator"],
        env["audio_validator"],
    ):
        for call in validator.validate_track.call_args_list:
            assert call.kwargs["cancel_event"] is event

            assert call.kwargs["profile"] == OutputProfile()

    for call in env["runner"].run.call_args_list:
        assert call.kwargs["timeout"] == 120.0
        assert call.kwargs["cancel_event"] is event


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 24, 1440, 1680, 14400],
)
def test_exact_sample_budget(
    environment,
    frames,
):

    assert environment["verifier"]._sample_budget(frames) == frames * 2000


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, False, 1.0, "1", None],
)
def test_invalid_frame_budget(
    environment,
    frames,
):

    with pytest.raises(MediaValidationError):
        environment["verifier"]._sample_budget(frames)


def test_oversized_frame_budget(environment):

    frames = MAX_PCM_BYTES // 8000 + 1

    with pytest.raises(MediaValidationError):
        environment["verifier"]._sample_budget(frames)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "hevc"),
        ("width", 1280),
        ("height", 720),
        ("pixel_format", "yuv444p"),
        ("average_frame_rate", Fraction(25)),
        ("counted_frame_count", 2),
        ("time_base", Fraction(1, 1000)),
        ("duration_ts", 999),
        ("start_time", Decimal("0.001")),
        ("start_time", None),
    ],
)
def test_invalid_video_metadata(
    environment,
    field,
    value,
):

    env = environment

    path = env["final_path"]

    env["metadata"][path] = replace(
        env["metadata"][path],
        streams=(
            replace(
                env["video"],
                **{field: value},
            ),
            replace(
                env["audio"],
                index=1,
            ),
        ),
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    env["runner"].run.assert_not_called()
    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "mp3"),
        ("sample_rate", 44100),
        ("channels", 1),
        ("channel_layout", "mono"),
        ("time_base", Fraction(1, 1000)),
        ("duration_ts", 1999),
        ("duration_ts", 2001),
        ("start_time", Decimal("0.001")),
        ("start_time", None),
    ],
)
def test_invalid_audio_metadata(
    environment,
    field,
    value,
):

    env = environment

    path = env["final_path"]

    audio = replace(
        env["audio"],
        index=1,
    )

    env["metadata"][path] = replace(
        env["metadata"][path],
        streams=(
            env["video"],
            replace(
                audio,
                **{field: value},
            ),
        ),
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    env["runner"].run.assert_not_called()
    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    "kind",
    ["container", "video-only", "audio-only", "extra-stream"],
)
def test_invalid_final_container(
    environment,
    kind,
):

    env = environment
    path = env["final_path"]

    metadata = env["metadata"][path]

    if kind == "container":
        metadata = replace(
            metadata,
            format_names=("matroska",),
        )

    elif kind == "video-only":
        metadata = replace(
            metadata,
            streams=(env["video"],),
        )

    elif kind == "audio-only":
        metadata = replace(
            metadata,
            streams=(env["audio"],),
        )

    else:
        metadata = replace(
            metadata,
            streams=(
                *metadata.streams,
                StreamMetadata(
                    index=2,
                    codec_type="subtitle",
                ),
            ),
        )

    env["metadata"][path] = metadata

    with pytest.raises(MediaValidationError):
        verify(env)

    env["runner"].run.assert_not_called()
    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    "source",
    ["video_path", "audio_path"],
)
def test_unexpected_source_stream(
    environment,
    source,
):

    env = environment

    path = env[source]

    env["metadata"][path] = replace(
        env["metadata"][path],
        streams=(
            env["video"],
            replace(env["audio"], index=1),
        ),
    )

    with pytest.raises(MediaValidationError):
        validate_sources(env)


@pytest.mark.parametrize(
    "selector",
    ["v:0", "a:0"],
)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("data_hash", HASH_A),
        ("pts", 1),
        ("dts", 1),
        ("duration", 1),
        ("size", "101"),
        ("stream_index", 99),
    ],
)
def test_packet_integrity_mismatch(
    environment,
    selector,
    field,
    value,
):

    env = environment

    def mutate(current, payload):

        if current == selector:
            payload["packets"][0][field] = value

    install_packet_runner(
        env,
        mutate=mutate,
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    "selector",
    ["v:0", "a:0"],
)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("extradata_hash", HASH_B),
        ("codec_name", "invalid"),
        ("time_base", "1/1000"),
    ],
)
def test_stream_configuration_mismatch(
    environment,
    selector,
    field,
    value,
):

    env = environment

    def mutate(current, payload):

        if current == selector:
            payload["streams"][0][field] = value

    install_packet_runner(
        env,
        mutate=mutate,
    )

    with pytest.raises(MediaValidationError):
        verify(env)

    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    "selector",
    ["v:0", "a:0"],
)
def test_extra_packet_rejected(
    environment,
    selector,
):

    env = environment

    def mutate(current, payload):

        if current == selector:
            payload["packets"].append(payload["packets"][0].copy())

    install_packet_runner(
        env,
        mutate=mutate,
    )

    with pytest.raises(MediaValidationError):
        verify(env)


def test_reordered_audio_packets_rejected(
    environment,
):

    env = environment

    def mutate(selector, payload):

        if selector == "a:0":
            payload["packets"].reverse()

    install_packet_runner(
        env,
        mutate=mutate,
    )

    with pytest.raises(MediaValidationError):
        verify(env)


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "SHA256:123",
        "SHA256:" + "g" * 64,
        "a" * 64,
        123,
    ],
)
def test_invalid_hash_metadata(
    environment,
    value,
):

    with pytest.raises(MediaValidationError):
        environment["verifier"]._hash(value)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "{",
        "null",
        "[]",
        "{}",
        '{"streams": [], "packets": [{}]}',
        '{"streams": [null], "packets": [{}]}',
        '{"streams": [{}, {}], "packets": [{}]}',
        '{"streams": [{}], "packets": []}',
        '{"streams": [{}], "packets": [null]}',
        '{"streams": [{}], "packets": [{}], "x": NaN}',
        '{"streams": [{}], "streams": [{}], "packets": [{}]}',
    ],
)
def test_invalid_packet_json(
    environment,
    raw,
):

    env = environment

    env["runner"].run.return_value = ProcessResult(
        ("ffprobe",),
        0,
        raw,
        "",
        0.01,
    )

    with pytest.raises(MediaValidationError):
        env["verifier"]._inspect_packets(
            env["video_path"],
            "v:0",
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
def test_process_errors(
    environment,
    error,
    expected,
):

    env = environment

    env["runner"].run.side_effect = error("Inspection failed.")

    with pytest.raises(expected):
        verify(env)

    env["decoder"].validate.assert_not_called()


def test_full_decode_failure(environment):

    env = environment

    install_packet_runner(env)

    env["decoder"].validate.side_effect = MediaValidationError("Full decode failed.")

    with pytest.raises(MediaValidationError):
        verify(env)


def test_pre_cancelled(environment):

    env = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        validate_sources(env, event)

    with pytest.raises(ProcessCancelledError):
        verify(env, event)

    env["probe"].inspect.assert_not_called()
    env["runner"].run.assert_not_called()


def test_cancel_during_packet_inspection(
    environment,
):

    env = environment

    event = Event()

    install_packet_runner(env)

    original = env["runner"].run.side_effect

    def run(*args, **kwargs):

        result = original(*args, **kwargs)

        event.set()

        return result

    env["runner"].run.side_effect = run

    with pytest.raises(ProcessCancelledError):
        verify(env, event)

    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    "validator",
    ["video_validator", "audio_validator"],
)
def test_track_verification_failure(
    environment,
    validator,
):

    env = environment

    env[validator].validate_track.side_effect = MediaValidationError("Track verification failed.")

    with pytest.raises(MediaValidationError):
        verify(env)

    env["runner"].run.assert_not_called()
    env["decoder"].validate.assert_not_called()
