"""Unit tests for sample-accurate audio composition."""

import hashlib
import wave
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.media import (
    MediaMetadata,
    StreamMetadata,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.audio_composer import (
    MAX_PCM_BYTES,
    PCM_FRAME_BYTES,
    SAMPLES_PER_FRAME,
    FFmpegAudioComposer,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult

PCM_A = b"\x10\x00\x20\x00"
PCM_B = b"\x30\x00\x40\x00"


def write_pcm(
    path,
    data,
    *,
    rate=48000,
    channels=2,
    width=2,
):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(width)
        output.setframerate(rate)
        output.writeframes(data)


def read_pcm(path):
    with wave.open(str(path), "rb") as audio:
        return audio.readframes(audio.getnframes())


@pytest.fixture
def environment(tmp_path):

    runner = Mock()
    probe = Mock()
    verifier = Mock()

    first = tmp_path / "first shot.mkv"
    second = tmp_path / "second shot.mkv"

    first.write_bytes(b"first")
    second.write_bytes(b"second")

    clips = (
        CompositionClip(first, 1),
        CompositionClip(second, 2),
    )

    reference = {
        b"first": PCM_A * 2000,
        b"second": PCM_B * 4000,
    }

    events = []
    masters = []

    video = StreamMetadata(
        index=0,
        codec_type="video",
        codec_name="h264",
        width=1920,
        height=1080,
        pixel_format="yuv420p",
        average_frame_rate=Fraction(24),
    )

    audio = StreamMetadata(
        index=1,
        codec_type="audio",
        codec_name="pcm_s16le",
        sample_rate=48000,
        channels=2,
        channel_layout="stereo",
    )

    def inspect(path, **kwargs):

        events.append("probe")

        data = path.read_bytes()

        frames = len(reference[data]) // 8000

        return MediaMetadata(
            path=path,
            format_names=("matroska", "webm"),
            streams=(
                replace(
                    video,
                    counted_frame_count=frames,
                ),
                audio,
            ),
        )

    def run(executable, arguments, **kwargs):

        destination = Path(arguments[-1])

        source = Path(arguments[arguments.index("-i") + 1])

        codec = arguments[arguments.index("-c:a") + 1]

        if codec == "copy":
            events.append("extract")

            write_pcm(
                destination,
                reference[source.read_bytes()],
            )

        elif codec == "aac":
            events.append("encode")

            masters.append(read_pcm(source))

            destination.write_bytes(b"encoded-aac")

        else:
            raise AssertionError(f"Unexpected codec: {codec}")

        return ProcessResult(
            (str(executable), *arguments),
            0,
            "",
            "",
            0.01,
        )

    def verify(path, **kwargs):

        events.append("verify")

        assert path.read_bytes() == b"encoded-aac"

    runner.run.side_effect = run
    probe.inspect.side_effect = inspect
    verifier.verify.side_effect = verify

    composer = FFmpegAudioComposer(
        tmp_path / "ffmpeg.exe",
        runner,
        probe,
        verifier,
    )

    return {
        "composer": composer,
        "runner": runner,
        "probe": probe,
        "verifier": verifier,
        "clips": clips,
        "target": tmp_path / "composed.mp4",
        "events": events,
        "masters": masters,
        "reference": reference,
        "video": video,
        "audio": audio,
    }


def compose(env, clips=None, event=None):

    return env["composer"].compose(
        env["clips"] if clips is None else clips,
        env["target"],
        profile=OutputProfile(),
        cancel_event=event,
    )


def assert_clean(env):

    assert not list(env["target"].parent.glob(".audio-compose-*"))


def test_successful_composition(environment):

    env = environment

    result = compose(env)

    assert result == env["target"].resolve()

    assert result.read_bytes() == b"encoded-aac"

    assert env["events"] == [
        "probe",
        "extract",
        "probe",
        "extract",
        "encode",
        "verify",
    ]

    assert env["masters"] == [PCM_A * 2000 + PCM_B * 4000]

    assert env["runner"].run.call_count == 3

    assert env["verifier"].verify.call_args.kwargs["expected_samples"] == 6000

    assert env["clips"][0].path.read_bytes() == b"first"
    assert env["clips"][1].path.read_bytes() == b"second"

    assert_clean(env)


def test_reverse_clip_order(environment):

    env = environment

    compose(
        env,
        tuple(reversed(env["clips"])),
    )

    assert env["masters"] == [PCM_B * 4000 + PCM_A * 2000]

    assert_clean(env)


def test_repeated_clip(environment):

    env = environment

    first = env["clips"][0]

    compose(
        env,
        (first, first, first),
    )

    assert env["masters"] == [PCM_A * 6000]

    assert env["runner"].run.call_count == 4

    assert_clean(env)


def test_single_aac_encoding(environment):

    env = environment

    compose(env)

    calls = [call.args[1] for call in env["runner"].run.call_args_list]

    codecs = [arguments[arguments.index("-c:a") + 1] for arguments in calls]

    assert codecs == ["copy", "copy", "aac"]


def test_safe_ffmpeg_arguments(environment):

    env = environment

    compose(env)

    calls = [call.args[1] for call in env["runner"].run.call_args_list]

    for arguments in calls:
        assert arguments[arguments.index("-protocol_whitelist") + 1] == "file"

        assert "-n" in arguments
        assert "-vn" in arguments
        assert "-sn" in arguments
        assert "-dn" in arguments

        for forbidden in (
            "-y",
            "-af",
            "-ar",
            "-ac",
            "-shortest",
            "-t",
        ):
            assert forbidden not in arguments

    encoding = calls[-1]

    expected = {
        "-c:a": "aac",
        "-profile:a": "aac_low",
        "-b:a": "192k",
        "-movie_timescale": "48000",
        "-use_editlist": "1",
        "-avoid_negative_ts": "disabled",
        "-movflags": "+faststart",
    }

    for option, value in expected.items():
        assert encoding[encoding.index(option) + 1] == value


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 24, 120, 1440, 14400],
)
def test_exact_sample_budget(frames):

    clips = (
        CompositionClip(
            Path("source.mkv"),
            frames,
        ),
    )

    assert FFmpegAudioComposer._target_samples(clips) == frames * 2000


def test_empty_sequence(environment):

    env = environment

    with pytest.raises(RenderError):
        compose(env, ())

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


def test_maximum_wav_budget():

    maximum = MAX_PCM_BYTES // (PCM_FRAME_BYTES * SAMPLES_PER_FRAME)

    clip = CompositionClip(
        Path("source.mkv"),
        maximum,
    )

    assert FFmpegAudioComposer._target_samples((clip,)) * PCM_FRAME_BYTES <= MAX_PCM_BYTES


def test_oversized_wav_rejected(environment):

    env = environment

    maximum = MAX_PCM_BYTES // (PCM_FRAME_BYTES * SAMPLES_PER_FRAME)

    clip = CompositionClip(
        env["clips"][0].path,
        maximum + 1,
    )

    with pytest.raises(
        RenderError,
        match="WAV size",
    ):
        compose(env, (clip,))

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()


@pytest.mark.parametrize(
    "kind",
    ["relative", "missing", "directory", "extension"],
)
def test_invalid_source(environment, kind):

    env = environment
    parent = env["target"].parent

    if kind == "relative":
        path = Path("relative.mkv")

    elif kind == "missing":
        path = parent / "missing.mkv"

    elif kind == "directory":
        path = parent / "directory.mkv"
        path.mkdir()

    else:
        path = parent / "wrong.mp4"
        path.write_bytes(b"invalid")

    with pytest.raises(RenderError):
        compose(
            env,
            (CompositionClip(path, 1),),
        )

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


@pytest.mark.parametrize(
    "kind",
    ["relative", "extension", "missing-parent", "file-parent"],
)
def test_invalid_destination(environment, kind):

    env = environment
    parent = env["target"].parent

    if kind == "relative":
        env["target"] = Path("relative.mp4")

    elif kind == "extension":
        env["target"] = parent / "wrong.wav"

    elif kind == "missing-parent":
        env["target"] = parent / "missing" / "audio.mp4"

    else:
        file_parent = parent / "not-directory"
        file_parent.write_bytes(b"file")
        env["target"] = file_parent / "audio.mp4"

    with pytest.raises(RenderError):
        compose(env)

    env["runner"].run.assert_not_called()


def test_existing_output_protected(environment):

    env = environment

    env["target"].write_bytes(b"protected")

    with pytest.raises(OutputExistsError):
        compose(env)

    assert env["target"].read_bytes() == b"protected"

    env["runner"].run.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "hevc"),
        ("width", 1280),
        ("height", 720),
        ("pixel_format", "yuv444p"),
        ("average_frame_rate", Fraction(25)),
        ("counted_frame_count", 2),
    ],
)
def test_invalid_video_profile(environment, field, value):

    env = environment

    video = replace(
        env["video"],
        counted_frame_count=1,
    )

    video = replace(video, **{field: value})

    env["probe"].inspect.side_effect = None

    env["probe"].inspect.return_value = MediaMetadata(
        path=env["clips"][0].path,
        format_names=("matroska",),
        streams=(video, env["audio"]),
    )

    with pytest.raises(
        MediaValidationError,
        match="video profile",
    ):
        compose(env)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "aac"),
        ("sample_rate", 44100),
        ("channels", 1),
        ("channel_layout", "mono"),
    ],
)
def test_invalid_pcm_profile(environment, field, value):

    env = environment

    audio = replace(
        env["audio"],
        **{field: value},
    )

    env["probe"].inspect.side_effect = None

    env["probe"].inspect.return_value = MediaMetadata(
        path=env["clips"][0].path,
        format_names=("matroska",),
        streams=(
            replace(
                env["video"],
                counted_frame_count=1,
            ),
            audio,
        ),
    )

    with pytest.raises(
        MediaValidationError,
        match="PCM profile",
    ):
        compose(env)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


@pytest.mark.parametrize(
    "kind",
    ["wrong-container", "video-only", "audio-only", "extra-stream"],
)
def test_invalid_source_container(environment, kind):

    env = environment

    video = replace(
        env["video"],
        counted_frame_count=1,
    )

    audio = env["audio"]

    formats = ("matroska",)
    streams = (video, audio)

    if kind == "wrong-container":
        formats = ("mp4",)

    elif kind == "video-only":
        streams = (video,)

    elif kind == "audio-only":
        streams = (audio,)

    else:
        streams = (
            video,
            audio,
            StreamMetadata(
                index=2,
                codec_type="subtitle",
            ),
        )

    env["probe"].inspect.side_effect = None

    env["probe"].inspect.return_value = MediaMetadata(
        path=env["clips"][0].path,
        format_names=formats,
        streams=streams,
    )

    with pytest.raises(MediaValidationError):
        compose(env)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


@pytest.mark.parametrize(
    ("rate", "channels", "width", "samples"),
    [
        (44100, 2, 2, 2000),
        (48000, 1, 2, 2000),
        (48000, 2, 1, 2000),
        (48000, 2, 2, 1999),
        (48000, 2, 2, 2001),
    ],
)
def test_invalid_extracted_pcm(
    environment,
    rate,
    channels,
    width,
    samples,
):

    env = environment

    def extract(executable, arguments, **kwargs):

        write_pcm(
            Path(arguments[-1]),
            bytes(samples * channels * width),
            rate=rate,
            channels=channels,
            width=width,
        )

        return ProcessResult(
            (str(executable), *arguments),
            0,
            "",
            "",
            0.01,
        )

    env["runner"].run.side_effect = extract

    with pytest.raises(MediaValidationError):
        compose(env)

    env["verifier"].verify.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


def test_corrupt_extracted_wav(environment):

    env = environment

    def extract(executable, arguments, **kwargs):

        Path(arguments[-1]).write_bytes(b"not a wave file")

        return ProcessResult(
            (str(executable), *arguments),
            0,
            "",
            "",
            0.01,
        )

    env["runner"].run.side_effect = extract

    with pytest.raises(MediaValidationError):
        compose(env)

    assert not env["target"].exists()
    assert_clean(env)


def test_truncated_extracted_pcm(environment):

    env = environment

    original_run = env["runner"].run.side_effect

    def truncate(executable, arguments, **kwargs):

        result = original_run(
            executable,
            arguments,
            **kwargs,
        )

        path = Path(arguments[-1])

        path.write_bytes(path.read_bytes()[:-4])

        return result

    env["runner"].run.side_effect = truncate

    with pytest.raises(
        MediaValidationError,
        match="Truncated source PCM",
    ):
        compose(env)

    assert not env["target"].exists()
    assert_clean(env)


def test_pcm_master_hash_mismatch(
    environment,
    monkeypatch,
):

    env = environment

    monkeypatch.setattr(
        env["composer"],
        "_pcm_signature",
        Mock(return_value="invalid-hash"),
    )

    with pytest.raises(
        MediaValidationError,
        match="master content mismatch",
    ):
        compose(env)

    env["verifier"].verify.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


def test_pcm_signature(environment, tmp_path):

    env = environment

    target = tmp_path / "signature.wav"

    data = PCM_A * 70000

    write_pcm(target, data)

    digest = env["composer"]._pcm_signature(
        target,
        70000,
        None,
    )

    assert digest == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ProcessExecutionError, RenderError),
        (ProcessCancelledError, ProcessCancelledError),
        (ProcessTimeoutError, ProcessTimeoutError),
    ],
)
def test_process_errors(environment, error, expected):

    env = environment

    env["runner"].run.side_effect = error("Process failed.")

    with pytest.raises(expected):
        compose(env)

    assert not env["target"].exists()
    assert_clean(env)


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [
        (1, ""),
        (0, "Unexpected error"),
        (1, "Process failed"),
    ],
)
def test_process_diagnostics(
    environment,
    returncode,
    stderr,
):

    env = environment

    env["runner"].run.side_effect = None

    env["runner"].run.return_value = ProcessResult(
        ("ffmpeg",),
        returncode,
        "",
        stderr,
        0.01,
    )

    with pytest.raises(RenderError):
        compose(env)

    assert not env["target"].exists()
    assert_clean(env)


def test_verification_failure(environment):

    env = environment

    env["verifier"].verify.side_effect = MediaValidationError("AAC validation failed.")

    with pytest.raises(MediaValidationError):
        compose(env)

    assert not env["target"].exists()
    assert_clean(env)


def test_pre_cancelled(environment):

    env = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        compose(env, event=event)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


def test_cancel_after_extraction(environment):

    env = environment

    event = Event()

    original_run = env["runner"].run.side_effect

    def cancel(*args, **kwargs):

        result = original_run(*args, **kwargs)

        event.set()

        return result

    env["runner"].run.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        compose(env, event=event)

    assert not env["target"].exists()
    assert_clean(env)


def test_cancel_after_verification(environment):

    env = environment

    event = Event()

    def cancel(*args, **kwargs):
        event.set()

    env["verifier"].verify.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        compose(env, event=event)

    assert not env["target"].exists()
    assert_clean(env)


def test_publication_collision(environment):

    env = environment

    def collide(*args, **kwargs):
        env["target"].write_bytes(b"protected")

    env["verifier"].verify.side_effect = collide

    with pytest.raises(OutputExistsError):
        compose(env)

    assert env["target"].read_bytes() == b"protected"
    assert_clean(env)


def test_hard_link_failure(
    environment,
    monkeypatch,
):

    env = environment

    monkeypatch.setattr(
        "ai_film_studio.infrastructure.audio_composer.os.link",
        Mock(side_effect=OSError("Hard link unavailable.")),
    )

    with pytest.raises(RenderError):
        compose(env)

    assert not env["target"].exists()
    assert_clean(env)


def test_event_and_timeout_propagation(environment):

    env = environment

    event = Event()

    compose(env, event=event)

    for call in env["runner"].run.call_args_list:
        assert call.kwargs["cancel_event"] is event
        assert call.kwargs["timeout"] == 120.0

    for call in env["probe"].inspect.call_args_list:
        assert call.kwargs["cancel_event"] is event
        assert call.kwargs["count_frames"] is True

    assert env["verifier"].verify.call_args.kwargs["cancel_event"] is event
