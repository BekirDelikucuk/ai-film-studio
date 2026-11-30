"""Workflow tests for production video composition verification."""

from dataclasses import replace
from fractions import Fraction
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.domain.media import (
    MediaMetadata,
    StreamMetadata,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)

HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64


@pytest.fixture
def environment(tmp_path):

    runner = Mock()
    probe = Mock()
    decoder = Mock()

    verifier = FFmpegVideoCompositionVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        runner,
        probe,
        decoder,
    )

    source = tmp_path / "source.mkv"
    target = tmp_path / "composed.mp4"

    clip = CompositionClip(source, 2)

    video = StreamMetadata(
        index=0,
        codec_type="video",
        codec_name="h264",
        width=1920,
        height=1080,
        pixel_format="yuv420p",
        average_frame_rate=Fraction(24),
        time_base=Fraction(1, 1000),
    )

    audio = StreamMetadata(
        index=1,
        codec_type="audio",
        codec_name="pcm_s16le",
        sample_rate=48000,
        channels=2,
        channel_layout="stereo",
    )

    metadata = MediaMetadata(
        path=source,
        format_names=("matroska", "webm"),
        streams=(video, audio),
    )

    stream = {
        "codec_name": "h264",
        "width": 1920,
        "height": 1080,
        "pix_fmt": "yuv420p",
        "sample_aspect_ratio": "1:1",
        "color_range": "tv",
        "avg_frame_rate": "24/1",
        "time_base": "1/1000",
        "nb_read_frames": "2",
    }

    packets = [
        {"pts": 0, "flags": "K__"},
        {"pts": 42, "flags": "___"},
    ]

    probe.inspect.return_value = metadata

    verifier._inspect_video = Mock(return_value=(stream, packets))

    return {
        "verifier": verifier,
        "runner": runner,
        "probe": probe,
        "decoder": decoder,
        "clip": clip,
        "source": source,
        "target": target,
        "metadata": metadata,
        "video": video,
        "audio": audio,
        "stream": stream,
        "packets": packets,
    }


def validate_sources(env, event=None):

    env["verifier"].validate_sources(
        (env["clip"],),
        profile=OutputProfile(),
        cancel_event=event,
    )


def configure_output(env):

    video = replace(
        env["video"],
        time_base=Fraction(1, 24000),
        duration_ts=2000,
    )

    env["probe"].inspect.return_value = MediaMetadata(
        path=env["target"],
        format_names=("mov", "mp4"),
        streams=(video,),
    )

    env["stream"]["time_base"] = "1/24000"
    env["stream"]["duration_ts"] = 2000

    env["packets"][:] = [
        {
            "pts": 0,
            "dts": 0,
            "duration": 1000,
        },
        {
            "pts": 1000,
            "dts": 1000,
            "duration": 1000,
        },
    ]

    env["verifier"]._decoded_frame_hashes = Mock(
        side_effect=[
            [HASH_A, HASH_B],
            [HASH_A, HASH_B],
        ]
    )


def verify_output(env, event=None):

    env["verifier"].verify(
        (env["clip"],),
        env["target"],
        profile=OutputProfile(),
        cancel_event=event,
    )


def test_valid_source(environment):

    validate_sources(environment)

    environment["decoder"].validate.assert_called_once_with(
        environment["source"],
        cancel_event=None,
    )


def test_empty_sources(environment):

    with pytest.raises(MediaValidationError):
        environment["verifier"].validate_sources(
            (),
            profile=OutputProfile(),
        )

    environment["probe"].inspect.assert_not_called()


@pytest.mark.parametrize(
    "layout",
    [None, "stereo"],
)
def test_accepted_pcm_channel_layout(environment, layout):
    env = environment

    env["probe"].inspect.return_value = replace(
        env["metadata"],
        streams=(
            env["video"],
            replace(
                env["audio"],
                channel_layout=layout,
            ),
        ),
    )

    validate_sources(env)


@pytest.mark.parametrize(
    "kind",
    [
        "container",
        "video-only",
        "audio-only",
        "extra-stream",
        "two-video-streams",
    ],
)
def test_invalid_source_container(environment, kind):
    env = environment
    metadata = env["metadata"]

    if kind == "container":
        metadata = replace(
            metadata,
            format_names=("mov", "mp4"),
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

    elif kind == "extra-stream":
        metadata = replace(
            metadata,
            streams=(
                env["video"],
                env["audio"],
                StreamMetadata(
                    index=2,
                    codec_type="subtitle",
                ),
            ),
        )

    else:
        metadata = replace(
            metadata,
            streams=(
                env["video"],
                replace(env["video"], index=1),
            ),
        )

    env["probe"].inspect.return_value = metadata

    with pytest.raises(MediaValidationError):
        validate_sources(env)

    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "aac"),
        ("codec_name", "pcm_s24le"),
        ("sample_rate", 44100),
        ("sample_rate", None),
        ("channels", 1),
        ("channels", 6),
        ("channel_layout", "mono"),
    ],
)
def test_invalid_source_pcm_profile(environment, field, value):
    env = environment

    audio = replace(
        env["audio"],
        **{field: value},
    )

    env["probe"].inspect.return_value = replace(
        env["metadata"],
        streams=(env["video"], audio),
    )

    with pytest.raises(
        MediaValidationError,
        match="PCM profile",
    ):
        validate_sources(env)


def test_invalid_source_time_base(environment):

    environment["stream"]["time_base"] = "1/24000"

    with pytest.raises(
        MediaValidationError,
        match="source video time base",
    ):
        validate_sources(environment)


def test_source_packet_count_mismatch(environment):

    environment["packets"].pop()

    with pytest.raises(
        MediaValidationError,
        match="source video packet count",
    ):
        validate_sources(environment)


def test_source_without_initial_keyframe(environment):

    environment["packets"][0]["flags"] = "___"

    with pytest.raises(
        MediaValidationError,
        match="keyframe",
    ):
        validate_sources(environment)


@pytest.mark.parametrize(
    "timestamp",
    [40, 41, 43, 100, -42],
)
def test_invalid_source_timestamp(environment, timestamp):
    environment["packets"][1]["pts"] = timestamp

    with pytest.raises(
        MediaValidationError,
        match="timestamp exceeds tolerance",
    ):
        validate_sources(environment)


def test_source_decode_failure(environment):

    environment["decoder"].validate.side_effect = MediaValidationError("Source decoding failed.")

    with pytest.raises(
        MediaValidationError,
        match="Source decoding failed",
    ):
        validate_sources(environment)


def test_source_validation_pre_cancelled(environment):

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        validate_sources(environment, event)

    environment["probe"].inspect.assert_not_called()


def test_source_validation_mid_loop_cancelled(environment):

    event = Mock(spec=Event)

    event.is_set.side_effect = [
        False,
        False,
        False,
        True,
    ]

    with pytest.raises(ProcessCancelledError):
        validate_sources(environment, event)

    environment["decoder"].validate.assert_not_called()


def test_successful_output_verification(environment):

    configure_output(environment)

    verify_output(environment)

    verifier = environment["verifier"]

    assert verifier._decoded_frame_hashes.call_count == 2

    environment["decoder"].validate.assert_called_once_with(
        environment["target"],
        cancel_event=None,
    )


def test_empty_output_sequence(environment):

    with pytest.raises(MediaValidationError):
        environment["verifier"].verify(
            (),
            environment["target"],
            profile=OutputProfile(),
        )


@pytest.mark.parametrize(
    "kind",
    ["container", "extra-audio", "audio-only"],
)
def test_invalid_output_streams(environment, kind):
    env = environment

    configure_output(env)

    metadata = env["probe"].inspect.return_value

    if kind == "container":
        metadata = replace(
            metadata,
            format_names=("matroska",),
        )

    elif kind == "extra-audio":
        metadata = replace(
            metadata,
            streams=(
                metadata.streams[0],
                env["audio"],
            ),
        )

    else:
        metadata = replace(
            metadata,
            streams=(env["audio"],),
        )

    env["probe"].inspect.return_value = metadata

    with pytest.raises(MediaValidationError):
        verify_output(env)

    env["decoder"].validate.assert_not_called()


@pytest.mark.parametrize(
    ("source_hashes", "output_hashes"),
    [
        ([], [HASH_A, HASH_B]),
        ([HASH_A], [HASH_A, HASH_B]),
        ([HASH_A, HASH_B, HASH_C], [HASH_A, HASH_B]),
        ([HASH_A, HASH_B], []),
        ([HASH_A, HASH_B], [HASH_A]),
        ([HASH_A, HASH_B], [HASH_A, HASH_B, HASH_C]),
    ],
)
def test_decoded_frame_count_mismatch(
    environment,
    source_hashes,
    output_hashes,
):
    configure_output(environment)

    environment["verifier"]._decoded_frame_hashes.side_effect = [
        source_hashes,
        output_hashes,
    ]

    with pytest.raises(
        MediaValidationError,
        match="decoded frame count mismatch",
    ):
        verify_output(environment)


@pytest.mark.parametrize(
    "hashes",
    [
        [HASH_B, HASH_A],
        [HASH_A, HASH_C],
        [HASH_A, HASH_A],
    ],
)
def test_decoded_content_mismatch(environment, hashes):
    configure_output(environment)

    environment["verifier"]._decoded_frame_hashes.side_effect = [
        [HASH_A, HASH_B],
        hashes,
    ]

    with pytest.raises(
        MediaValidationError,
        match="Decoded video content mismatch",
    ):
        verify_output(environment)

    environment["decoder"].validate.assert_not_called()


def test_ordered_multiple_clip_hashes(environment):

    env = environment

    configure_output(env)

    second = CompositionClip(
        env["source"].with_name("second.mkv"),
        1,
    )

    env["stream"]["nb_read_frames"] = "3"
    env["stream"]["duration_ts"] = 3000

    env["packets"].append(
        {
            "pts": 2000,
            "dts": 2000,
            "duration": 1000,
        }
    )

    verifier = env["verifier"]

    verifier._decoded_frame_hashes.side_effect = [
        [HASH_A, HASH_B],
        [HASH_C],
        [HASH_A, HASH_B, HASH_C],
    ]

    verifier.verify(
        (env["clip"], second),
        env["target"],
        profile=OutputProfile(),
    )

    paths = [call.args[0] for call in verifier._decoded_frame_hashes.call_args_list]

    assert paths == [
        env["source"],
        second.path,
        env["target"],
    ]


def test_final_decode_failure(environment):

    configure_output(environment)

    environment["decoder"].validate.side_effect = MediaValidationError("Final decoding failed.")

    with pytest.raises(
        MediaValidationError,
        match="Final decoding failed",
    ):
        verify_output(environment)


def test_output_verification_pre_cancelled(environment):

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verify_output(environment, event)

    environment["probe"].inspect.assert_not_called()


def test_cancellation_after_source_hashing(environment):

    configure_output(environment)

    event = Event()

    def cancel(*args, **kwargs):
        event.set()
        return [HASH_A, HASH_B]

    environment["verifier"]._decoded_frame_hashes.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        verify_output(environment, event)

    environment["decoder"].validate.assert_not_called()


def test_cancellation_after_final_decode(environment):

    configure_output(environment)

    event = Event()

    def cancel(*args, **kwargs):
        event.set()

    environment["decoder"].validate.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        verify_output(environment, event)


def test_verification_event_propagation(environment):

    configure_output(environment)

    event = Event()

    verify_output(environment, event)

    environment["probe"].inspect.assert_called_once_with(
        environment["target"],
        cancel_event=event,
    )

    environment["decoder"].validate.assert_called_once_with(
        environment["target"],
        cancel_event=event,
    )
