"""Workflow and safety tests for final audiovisual composition."""

import os
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
    UnsafePathError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)
from ai_film_studio.infrastructure.final_media_composer import (
    MAX_PCM_BYTES,
    FFmpegFinalMediaComposer,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult

VIDEO = b"synthetic-video-source"
AUDIO = b"synthetic-audio-source"
FINAL = b"synthetic-final-media"
OLD = b"previous-final-media"


@pytest.fixture
def environment(tmp_path):

    root = tmp_path.resolve()

    video = root / "video.mp4"
    audio = root / "audio.mp4"
    target = root / "final.mp4"

    video.write_bytes(VIDEO)
    audio.write_bytes(AUDIO)

    runner = Mock()
    verifier = Mock()

    publisher = AtomicOutputPublisher()

    events = []

    def validate_sources(
        video_path,
        audio_path,
        **kwargs,
    ):

        events.append("validate_sources")

        assert video_path != video
        assert audio_path != audio

        assert video_path.read_bytes() == VIDEO
        assert audio_path.read_bytes() == AUDIO

    def run(
        executable,
        arguments,
        **kwargs,
    ):

        events.append("remux")

        inputs = [
            Path(arguments[index + 1]) for index, value in enumerate(arguments) if value == "-i"
        ]

        assert len(inputs) == 2

        assert inputs[0].read_bytes() == VIDEO
        assert inputs[1].read_bytes() == AUDIO

        destination = Path(arguments[-1])

        assert destination != target

        destination.write_bytes(FINAL)

        return ProcessResult(
            (str(executable), *arguments),
            0,
            "",
            "",
            0.01,
        )

    def verify(
        video_path,
        audio_path,
        final_path,
        **kwargs,
    ):

        events.append("verify")

        assert video_path.read_bytes() == VIDEO
        assert audio_path.read_bytes() == AUDIO
        assert final_path.read_bytes() == FINAL

    runner.run.side_effect = run

    verifier.validate_sources.side_effect = validate_sources

    verifier.verify.side_effect = verify

    composer = FFmpegFinalMediaComposer(
        root / "ffmpeg.exe",
        runner,
        verifier,
        publisher,
    )

    return {
        "composer": composer,
        "runner": runner,
        "verifier": verifier,
        "publisher": publisher,
        "video": video,
        "audio": audio,
        "target": target,
        "events": events,
    }


def compose(
    env,
    *,
    frames=24,
    overwrite=False,
    event=None,
):

    return env["composer"].compose(
        env["video"],
        env["audio"],
        env["target"],
        expected_frames=frames,
        profile=OutputProfile(),
        overwrite=overwrite,
        cancel_event=event,
    )


def assert_clean(env):

    assert not list(env["video"].parent.glob(".final-compose-*"))


def assert_sources(env):

    assert env["video"].read_bytes() == VIDEO
    assert env["audio"].read_bytes() == AUDIO


def test_successful_composition(environment):

    env = environment

    result = compose(env)

    assert result == env["target"]

    assert result.read_bytes() == FINAL

    assert env["events"] == [
        "validate_sources",
        "remux",
        "verify",
    ]

    assert_sources(env)
    assert_clean(env)


def test_publication_occurs_after_verification(
    environment,
    monkeypatch,
):

    env = environment

    publish = env["publisher"].publish

    def tracked_publish(*args, **kwargs):

        assert env["events"] == [
            "validate_sources",
            "remux",
            "verify",
        ]

        env["events"].append("publish")

        return publish(*args, **kwargs)

    monkeypatch.setattr(
        env["publisher"],
        "publish",
        tracked_publish,
    )

    compose(env)

    assert env["events"][-1] == "publish"

    assert_sources(env)
    assert_clean(env)


def test_exact_stream_copy_arguments(
    environment,
):

    env = environment

    compose(env)

    arguments = env["runner"].run.call_args.args[1]

    expected = {
        "-c:v": "copy",
        "-c:a": "copy",
        "-avoid_negative_ts": "disabled",
        "-use_editlist": "1",
        "-video_track_timescale": "24000",
        "-movie_timescale": "48000",
        "-movflags": "+faststart+write_colr",
        "-color_range": "tv",
        "-f": "mp4",
    }

    for option, value in expected.items():
        assert arguments[arguments.index(option) + 1] == value

    assert "-copyts" in arguments
    assert "-n" in arguments
    assert "-xerror" in arguments

    assert arguments.count("-i") == 2

    assert arguments.count("-protocol_whitelist") == 2

    assert arguments.count("-format_whitelist") == 2

    assert [arguments[index + 1] for index, value in enumerate(arguments) if value == "-map"] == [
        "0:v:0",
        "1:a:0",
    ]

    for option in (
        "-y",
        "-t",
        "-shortest",
        "-af",
        "-vf",
        "-ar",
        "-ac",
    ):
        assert option not in arguments


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 24, 1440, 1680, 14400],
)
def test_valid_frame_budget(frames):

    FFmpegFinalMediaComposer._validate_frame_budget(frames)


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, False, 24.0, "24", None],
)
def test_invalid_frame_budget(environment, frames):

    env = environment

    with pytest.raises(RenderError):
        compose(env, frames=frames)

    env["runner"].run.assert_not_called()

    env["verifier"].validate_sources.assert_not_called()

    assert not env["target"].exists()
    assert_clean(env)


def test_maximum_frame_budget():

    frames = MAX_PCM_BYTES // 8000

    FFmpegFinalMediaComposer._validate_frame_budget(frames)


def test_oversized_frame_budget(environment):

    env = environment

    frames = MAX_PCM_BYTES // 8000 + 1

    with pytest.raises(RenderError):
        compose(env, frames=frames)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()


def test_existing_output_protected(environment):

    env = environment

    env["target"].write_bytes(OLD)

    with pytest.raises(OutputExistsError):
        compose(env)

    env["runner"].run.assert_not_called()

    env["verifier"].validate_sources.assert_not_called()

    assert env["target"].read_bytes() == OLD

    assert_sources(env)
    assert_clean(env)


def test_authorized_overwrite(environment):

    env = environment

    env["target"].write_bytes(OLD)

    result = compose(
        env,
        overwrite=True,
    )

    assert result.read_bytes() == FINAL

    assert_sources(env)
    assert_clean(env)


def test_existing_output_preserved_during_verification(
    environment,
):

    env = environment

    env["target"].write_bytes(OLD)

    original = env["verifier"].verify.side_effect

    def verify(*args, **kwargs):

        assert env["target"].read_bytes() == OLD

        original(*args, **kwargs)

    env["verifier"].verify.side_effect = verify

    compose(env, overwrite=True)

    assert env["target"].read_bytes() == FINAL


@pytest.mark.parametrize(
    "field",
    ["video", "audio"],
)
@pytest.mark.parametrize(
    "kind",
    ["missing", "empty", "directory", "relative", "extension"],
)
def test_invalid_source(
    environment,
    field,
    kind,
):

    env = environment

    root = env["target"].parent

    original = env[field]

    if kind == "missing":
        path = root / "missing.mp4"

    elif kind == "empty":
        path = root / "empty.mp4"
        path.touch()

    elif kind == "directory":
        path = root / "directory.mp4"
        path.mkdir()

    elif kind == "relative":
        path = Path("relative.mp4")

    else:
        path = root / "wrong.mkv"
        path.write_bytes(b"invalid")

    env[field] = path

    env["target"].write_bytes(OLD)

    with pytest.raises((UnsafePathError, RenderError)):
        compose(env, overwrite=True)

    env["runner"].run.assert_not_called()

    assert env["target"].read_bytes() == OLD

    env[field] = original

    assert_sources(env)
    assert_clean(env)


@pytest.mark.parametrize(
    "field",
    ["video", "audio"],
)
def test_output_is_original_source(
    environment,
    field,
):

    env = environment

    env["target"] = env[field]

    with pytest.raises(UnsafePathError):
        compose(env, overwrite=True)

    env["runner"].run.assert_not_called()

    assert_sources(env)
    assert_clean(env)


@pytest.mark.parametrize(
    "field",
    ["video", "audio"],
)
def test_output_aliases_original_source(
    environment,
    field,
):

    env = environment

    os.link(
        env[field],
        env["target"],
    )

    with pytest.raises(UnsafePathError):
        compose(env, overwrite=True)

    env["runner"].run.assert_not_called()

    assert os.path.samefile(
        env[field],
        env["target"],
    )

    assert_sources(env)
    assert_clean(env)


def test_identical_inputs_rejected(environment):

    env = environment

    env["audio"] = env["video"]

    with pytest.raises(UnsafePathError):
        compose(env)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()


def test_hard_linked_inputs_rejected(environment):

    env = environment

    env["audio"].unlink()

    os.link(
        env["video"],
        env["audio"],
    )

    with pytest.raises(UnsafePathError):
        compose(env)

    env["runner"].run.assert_not_called()

    assert not env["target"].exists()


@pytest.mark.parametrize(
    "stage",
    ["validate_sources", "verify"],
)
@pytest.mark.parametrize(
    "existing",
    [False, True],
)
def test_verification_failure(
    environment,
    stage,
    existing,
):

    env = environment

    if existing:
        env["target"].write_bytes(OLD)

    getattr(
        env["verifier"],
        stage,
    ).side_effect = MediaValidationError("Verification failed.")

    with pytest.raises(MediaValidationError):
        compose(env, overwrite=existing)

    if existing:
        assert env["target"].read_bytes() == OLD
    else:
        assert not env["target"].exists()

    if stage == "validate_sources":
        env["runner"].run.assert_not_called()

        env["verifier"].verify.assert_not_called()

    assert_sources(env)
    assert_clean(env)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ProcessExecutionError, RenderError),
        (ProcessCancelledError, ProcessCancelledError),
        (ProcessTimeoutError, ProcessTimeoutError),
    ],
)
def test_process_failure(
    environment,
    error,
    expected,
):

    env = environment

    env["target"].write_bytes(OLD)

    env["runner"].run.side_effect = error("Process failure.")

    with pytest.raises(expected):
        compose(env, overwrite=True)

    env["verifier"].verify.assert_not_called()

    assert env["target"].read_bytes() == OLD

    assert_sources(env)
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

    env["verifier"].verify.assert_not_called()

    assert not env["target"].exists()

    assert_sources(env)
    assert_clean(env)


def test_pre_cancelled(environment):

    env = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        compose(env, event=event)

    env["runner"].run.assert_not_called()

    env["verifier"].validate_sources.assert_not_called()

    assert not env["target"].exists()


@pytest.mark.parametrize(
    "stage",
    ["validate_sources", "remux", "verify"],
)
def test_cancel_during_workflow(
    environment,
    stage,
):

    env = environment

    env["target"].write_bytes(OLD)

    event = Event()

    if stage == "remux":
        operation = env["runner"].run
    else:
        operation = getattr(
            env["verifier"],
            stage,
        )

    original = operation.side_effect

    def cancel(*args, **kwargs):

        result = original(*args, **kwargs)

        event.set()

        return result

    operation.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        compose(
            env,
            overwrite=True,
            event=event,
        )

    assert env["target"].read_bytes() == OLD

    assert_sources(env)
    assert_clean(env)


def test_late_output_collision(environment):

    env = environment

    original = env["verifier"].verify.side_effect

    def verify(*args, **kwargs):

        original(*args, **kwargs)

        env["target"].write_bytes(OLD)

    env["verifier"].verify.side_effect = verify

    with pytest.raises(OutputExistsError):
        compose(env)

    assert env["target"].read_bytes() == OLD

    assert_sources(env)
    assert_clean(env)


@pytest.mark.parametrize(
    "field",
    ["video", "audio"],
)
def test_late_source_alias_rejected(
    environment,
    field,
):

    env = environment

    original = env["verifier"].verify.side_effect

    def verify(*args, **kwargs):

        original(*args, **kwargs)

        os.link(
            env[field],
            env["target"],
        )

    env["verifier"].verify.side_effect = verify

    with pytest.raises(UnsafePathError):
        compose(env, overwrite=True)

    assert os.path.samefile(
        env[field],
        env["target"],
    )

    assert_sources(env)
    assert_clean(env)


def test_publication_failure(
    environment,
    monkeypatch,
):

    env = environment

    env["target"].write_bytes(OLD)

    monkeypatch.setattr(
        os,
        "replace",
        Mock(side_effect=PermissionError("Output is locked.")),
    )

    with pytest.raises(RenderError):
        compose(env, overwrite=True)

    assert env["target"].read_bytes() == OLD

    assert_sources(env)
    assert_clean(env)


def test_multichunk_staging(
    environment,
    tmp_path,
):

    source = tmp_path / "large-source.mp4"
    target = tmp_path / "large-copy.mp4"

    content = bytes(range(256)) * 10000

    source.write_bytes(content)

    environment["composer"]._stage(
        source,
        target,
        None,
    )

    assert target.read_bytes() == content
    assert source.read_bytes() == content


def test_cancelled_staging(
    environment,
    tmp_path,
):

    source = environment["video"]

    target = tmp_path / "cancelled-copy.mp4"

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        environment["composer"]._stage(
            source,
            target,
            event,
        )

    assert source.read_bytes() == VIDEO


def test_context_propagation(environment):

    env = environment

    event = Event()

    compose(
        env,
        frames=1680,
        event=event,
    )

    for operation in (
        env["verifier"].validate_sources,
        env["verifier"].verify,
    ):
        kwargs = operation.call_args.kwargs

        assert kwargs["expected_frames"] == 1680
        assert kwargs["cancel_event"] is event
        assert kwargs["profile"] == OutputProfile()

    kwargs = env["runner"].run.call_args.kwargs

    assert kwargs["timeout"] == 120.0
    assert kwargs["cancel_event"] is event
