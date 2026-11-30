"""Test complete shot verification workflows and failure handling."""

import hashlib
import json
import wave
from dataclasses import replace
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
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.complete_shot_verifier import (
    FFmpegCompleteShotVerifier,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult


def create_pcm(
    path: Path,
    *,
    samples: int = 2000,
    channels: int = 2,
    width: int = 2,
    rate: int = 48000,
    value: int = 0,
) -> bytes:

    data = bytes([value]) * samples * channels * width

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(rate)
        audio.writeframes(data)

    return data


@pytest.fixture
def shot():
    return Shot(
        shot_id="verify-shot",
        image_path="image.png",
        duration_frames=1,
    )


@pytest.fixture
def dependencies(tmp_path):

    runner = Mock()
    probe = Mock()
    decoder = Mock()

    video = StreamMetadata(
        index=0,
        codec_type="video",
        codec_name="h264",
        width=1920,
        height=1080,
        pixel_format="yuv420p",
        average_frame_rate=Fraction(24),
        counted_frame_count=1,
        time_base=Fraction(1, 1000),
    )

    audio = StreamMetadata(
        index=1,
        codec_type="audio",
        codec_name="pcm_s16le",
        sample_rate=48000,
        channels=2,
        channel_layout="stereo",
        time_base=Fraction(1, 1000),
    )

    probe.inspect.return_value = MediaMetadata(
        path=tmp_path / "complete.mkv",
        format_names=("matroska", "webm"),
        streams=(video, audio),
    )

    video_stream = {
        "index": 0,
        "codec_type": "video",
        "sample_aspect_ratio": "1:1",
        "color_range": "tv",
        "extradata_hash": "SHA256:" + "a" * 64,
    }

    video_packet = {
        "stream_index": 0,
        "pts_time": "0.000000",
        "data_hash": "SHA256:" + "b" * 64,
    }

    before = {
        "streams": [video_stream],
        "packets": [video_packet],
        "format": {"duration": "0.042000"},
    }

    after = {
        "streams": [
            video_stream,
            {"index": 1, "codec_type": "audio"},
        ],
        "packets": [
            video_packet,
            {
                "stream_index": 1,
                "pts_time": "0.000000",
                "size": "8000",
            },
        ],
        "format": {"duration": "0.042000"},
    }

    def execute(executable, arguments, **kwargs):

        if "-show_packets" in arguments:
            payload = before if Path(arguments[-1]).name == "video.mkv" else after
            stdout = json.dumps(payload)
        else:
            create_pcm(Path(arguments[-1]), value=1)
            stdout = ""

        return ProcessResult(
            tuple([str(executable), *arguments]),
            0,
            stdout,
            "",
            0.01,
        )

    runner.run.side_effect = execute

    return {
        "runner": runner,
        "probe": probe,
        "decoder": decoder,
    }


@pytest.fixture
def verifier(tmp_path, dependencies):

    return FFmpegCompleteShotVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        dependencies["runner"],
        dependencies["probe"],
        dependencies["decoder"],
        probe_timeout=15,
        process_timeout=45,
    )


@pytest.fixture
def media_paths(tmp_path):

    video = tmp_path / "video.mkv"
    audio = tmp_path / "audio.wav"
    complete = tmp_path / "complete.mkv"

    video.write_bytes(b"video")
    complete.write_bytes(b"complete")

    create_pcm(audio, value=1)

    return video, audio, complete


def run_verification(
    verifier,
    media_paths,
    shot,
    *,
    cancel_event=None,
):
    verifier.verify(
        *media_paths,
        shot=shot,
        profile=OutputProfile(),
        cancel_event=cancel_event,
    )


def test_successful_verification(verifier, dependencies, media_paths, shot, tmp_path):
    run_verification(verifier, media_paths, shot)

    dependencies["probe"].inspect.assert_called_once()
    dependencies["decoder"].validate.assert_called_once()

    assert dependencies["runner"].run.call_count == 3
    assert not list(tmp_path.glob(".complete-verify-*"))


def test_pcm_signature(verifier, tmp_path):

    path = tmp_path / "audio.wav"
    data = create_pcm(path, value=7)

    assert verifier._pcm_signature(path, 2000, None) == (
        2000,
        hashlib.sha256(data).hexdigest(),
    )


def test_large_pcm_chunk_read(verifier, tmp_path):

    path = tmp_path / "large.wav"

    data = create_pcm(
        path,
        samples=70000,
        value=3,
    )

    assert verifier._pcm_signature(path, 70000, None) == (
        70000,
        hashlib.sha256(data).hexdigest(),
    )


@pytest.mark.parametrize(
    "options",
    [
        {"channels": 1},
        {"width": 1},
        {"width": 3},
        {"rate": 44100},
    ],
)
def test_invalid_pcm_format(verifier, tmp_path, options):

    path = tmp_path / "invalid.wav"
    create_pcm(path, **options)

    with pytest.raises(
        MediaValidationError,
        match="Unexpected decoded PCM format",
    ):
        verifier._pcm_signature(path, 2000, None)


@pytest.mark.parametrize("samples", [1999, 2001])
def test_invalid_pcm_count(verifier, tmp_path, samples):

    path = tmp_path / "audio.wav"
    create_pcm(path, samples=samples)

    with pytest.raises(
        MediaValidationError,
        match="Unexpected decoded PCM sample count",
    ):
        verifier._pcm_signature(path, 2000, None)


def test_truncated_pcm(verifier, tmp_path):

    path = tmp_path / "truncated.wav"
    create_pcm(path)

    path.write_bytes(path.read_bytes()[:-100])

    with pytest.raises(
        MediaValidationError,
        match="Truncated decoded PCM data",
    ):
        verifier._pcm_signature(path, 2000, None)


@pytest.mark.parametrize("kind", ["missing", "malformed"])
def test_unreadable_pcm(verifier, tmp_path, kind):

    path = tmp_path / "audio.wav"

    if kind == "malformed":
        path.write_bytes(b"not a wav file")

    with pytest.raises(MediaValidationError):
        verifier._pcm_signature(path, 2000, None)


def test_pcm_cancellation(verifier, tmp_path):

    path = tmp_path / "audio.wav"
    create_pcm(path)

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verifier._pcm_signature(path, 2000, event)


def test_pcm_content_mismatch(verifier, dependencies, media_paths, shot, tmp_path):
    create_pcm(media_paths[1], value=2)

    with pytest.raises(
        MediaValidationError,
        match="Decoded PCM content differs",
    ):
        run_verification(verifier, media_paths, shot)

    dependencies["decoder"].validate.assert_not_called()

    assert not list(tmp_path.glob(".complete-verify-*"))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "hevc"),
        ("width", 1280),
        ("height", 720),
        ("pixel_format", "yuv444p"),
        ("average_frame_rate", Fraction(30)),
        ("counted_frame_count", 2),
    ],
)
def test_invalid_video_metadata(verifier, dependencies, media_paths, shot, field, value):
    metadata = dependencies["probe"].inspect.return_value

    video = replace(
        metadata.video_streams[0],
        **{field: value},
    )

    dependencies["probe"].inspect.return_value = replace(
        metadata,
        streams=(video, metadata.audio_streams[0]),
    )

    with pytest.raises(
        MediaValidationError,
        match="Unexpected complete shot video profile",
    ):
        run_verification(verifier, media_paths, shot)

    dependencies["runner"].run.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "aac"),
        ("sample_rate", 44100),
        ("channels", 1),
        ("channel_layout", "mono"),
    ],
)
def test_invalid_audio_metadata(verifier, dependencies, media_paths, shot, field, value):
    metadata = dependencies["probe"].inspect.return_value

    audio = replace(
        metadata.audio_streams[0],
        **{field: value},
    )

    dependencies["probe"].inspect.return_value = replace(
        metadata,
        streams=(metadata.video_streams[0], audio),
    )

    with pytest.raises(
        MediaValidationError,
        match="Unexpected complete shot audio profile",
    ):
        run_verification(verifier, media_paths, shot)


def test_invalid_container(verifier, dependencies, media_paths, shot):
    metadata = dependencies["probe"].inspect.return_value

    dependencies["probe"].inspect.return_value = replace(
        metadata,
        format_names=("mov", "mp4"),
    )

    with pytest.raises(
        MediaValidationError,
        match="Expected Matroska container",
    ):
        run_verification(verifier, media_paths, shot)


def test_invalid_stream_count(verifier, dependencies, media_paths, shot):
    metadata = dependencies["probe"].inspect.return_value

    dependencies["probe"].inspect.return_value = replace(
        metadata,
        streams=metadata.video_streams,
    )

    with pytest.raises(
        MediaValidationError,
        match="Expected exactly one video and one audio stream",
    ):
        run_verification(verifier, media_paths, shot)


@pytest.mark.parametrize("index", [0, 1])
def test_invalid_time_base(verifier, dependencies, media_paths, shot, index):
    metadata = dependencies["probe"].inspect.return_value
    streams = list(metadata.streams)

    streams[index] = replace(
        streams[index],
        time_base=Fraction(1, 90000),
    )

    dependencies["probe"].inspect.return_value = replace(
        metadata,
        streams=tuple(streams),
    )

    with pytest.raises(
        MediaValidationError,
        match="Unexpected Matroska time base",
    ):
        run_verification(verifier, media_paths, shot)


@pytest.mark.parametrize(
    "payload",
    ["", "{", "[]", "null", '"text"'],
)
def test_invalid_json(verifier, dependencies, media_paths, shot, payload):
    runner = dependencies["runner"]

    runner.run.side_effect = None
    runner.run.return_value = ProcessResult(("ffprobe",), 0, payload, "", 0.01)

    with pytest.raises(MediaValidationError):
        run_verification(verifier, media_paths, shot)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"streams": None},
        {"streams": [None]},
        {"streams": [{"codec_type": "video"}]},
    ],
)
def test_invalid_packet_structure(verifier, dependencies, media_paths, shot, payload):
    runner = dependencies["runner"]

    runner.run.side_effect = None
    runner.run.return_value = ProcessResult(
        ("ffprobe",),
        0,
        json.dumps(payload),
        "",
        0.01,
    )

    with pytest.raises(MediaValidationError):
        run_verification(verifier, media_paths, shot)


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (ProcessExecutionError, MediaValidationError),
        (ProcessTimeoutError, ProcessTimeoutError),
        (ProcessCancelledError, ProcessCancelledError),
    ],
)
def test_process_failure(
    verifier,
    dependencies,
    media_paths,
    shot,
    failure,
    expected,
):
    dependencies["runner"].run.side_effect = failure("Verification process failed")

    with pytest.raises(expected):
        run_verification(verifier, media_paths, shot)


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [(1, ""), (0, "unexpected error")],
)
def test_bad_process_result(
    verifier,
    dependencies,
    media_paths,
    shot,
    returncode,
    stderr,
):
    runner = dependencies["runner"]

    runner.run.side_effect = None

    runner.run.return_value = ProcessResult(
        ("ffprobe",),
        returncode,
        "{}",
        stderr,
        0.01,
    )

    with pytest.raises(MediaValidationError):
        run_verification(verifier, media_paths, shot)


def test_decode_failure(verifier, dependencies, media_paths, shot, tmp_path):
    dependencies["decoder"].validate.side_effect = MediaValidationError("Decode failed")

    with pytest.raises(
        MediaValidationError,
        match="Decode failed",
    ):
        run_verification(verifier, media_paths, shot)

    assert not list(tmp_path.glob(".complete-verify-*"))


def test_pre_cancelled_workflow(verifier, dependencies, media_paths, shot):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        run_verification(
            verifier,
            media_paths,
            shot,
            cancel_event=event,
        )

    dependencies["probe"].inspect.assert_not_called()
    dependencies["runner"].run.assert_not_called()


def test_cancel_event_and_timeout_propagation(verifier, dependencies, media_paths, shot):
    event = Event()

    run_verification(
        verifier,
        media_paths,
        shot,
        cancel_event=event,
    )

    calls = dependencies["runner"].run.call_args_list

    assert [call.kwargs["timeout"] for call in calls] == [15, 15, 45]

    for call in calls:
        assert call.kwargs["cancel_event"] is event

    assert dependencies["decoder"].validate.call_args.kwargs["cancel_event"] is event


def test_cancel_after_decode(verifier, dependencies, media_paths, shot):
    event = Event()

    def cancel(*args, **kwargs):
        event.set()

    dependencies["decoder"].validate.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        run_verification(
            verifier,
            media_paths,
            shot,
            cancel_event=event,
        )
