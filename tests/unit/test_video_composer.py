"""Unit tests for ordered video composition."""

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
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.process_runner import ProcessResult
from ai_film_studio.infrastructure.video_composer import (
    FFmpegVideoComposer,
)


@pytest.fixture
def environment(tmp_path):

    runner = Mock()
    verifier = Mock()
    events = []

    def run(executable, arguments, **kwargs):

        target = Path(arguments[-1])

        if "-bsf:v" in arguments:
            events.append("correct")
            target.write_bytes(b"corrected-video")
        else:
            events.append("concat")
            target.write_bytes(b"uncorrected-video")

        return ProcessResult(
            (str(executable), *arguments),
            0,
            "",
            "",
            0.01,
        )

    def validate_sources(clips, **kwargs):

        events.append("validate_sources")

        assert [clip.frame_count for clip in clips] == [1, 13]

        assert [clip.path.read_bytes() for clip in clips] == [b"first", b"second"]

        assert [clip.path.name for clip in clips] == ["shot-000000.mkv", "shot-000001.mkv"]

    runner.run.side_effect = run

    verifier.validate_sources.side_effect = validate_sources

    verifier.validate_uncorrected.side_effect = lambda *args, **kwargs: events.append(
        "validate_uncorrected"
    )

    verifier.verify.side_effect = lambda *args, **kwargs: events.append("verify")

    first = tmp_path / "first shot.mkv"
    second = tmp_path / "second shot.mkv"

    first.write_bytes(b"first")
    second.write_bytes(b"second")

    clips = (
        CompositionClip(first, 1),
        CompositionClip(second, 13),
    )

    composer = FFmpegVideoComposer(
        tmp_path / "ffmpeg.exe",
        runner,
        verifier,
    )

    target = tmp_path / "composed.mp4"

    return (
        composer,
        runner,
        verifier,
        clips,
        target,
        events,
    )


def assert_clean(target):

    assert not list(target.parent.glob(".video-compose-*"))


def test_successful_composition(environment):

    composer, runner, verifier, clips, target, events = environment

    result = composer.compose(
        clips,
        target,
        profile=OutputProfile(),
    )

    assert result == target.resolve()
    assert result.read_bytes() == b"corrected-video"

    assert events == [
        "validate_sources",
        "concat",
        "validate_uncorrected",
        "correct",
        "verify",
    ]

    assert runner.run.call_count == 2
    assert verifier.verify.call_count == 1

    assert clips[0].path.read_bytes() == b"first"
    assert clips[1].path.read_bytes() == b"second"

    assert_clean(target)


def test_stream_copy_arguments(environment):

    composer, runner, _, clips, target, _ = environment

    composer.compose(
        clips,
        target,
        profile=OutputProfile(),
    )

    first = runner.run.call_args_list[0].args[1]
    second = runner.run.call_args_list[1].args[1]

    for arguments in (first, second):
        assert arguments[arguments.index("-c:v") + 1] == "copy"
        assert arguments[arguments.index("-protocol_whitelist") + 1] == "file"

        assert "-an" in arguments
        assert "-n" in arguments
        assert "-y" not in arguments
        assert "-shortest" not in arguments
        assert "libx264" not in arguments

    assert first[first.index("-safe") + 1] == "1"

    assert second[second.index("-color_range") + 1] == "tv"

    assert second[second.index("-bsf:v") + 1] == (
        "setts=pts=round(PTS/1000)*1000:dts=round(DTS/1000)*1000:duration=1000"
    )

    assert second[second.index("-video_track_timescale") + 1] == "24000"

    assert "+faststart+write_colr" in second


def test_empty_sequence(environment):

    composer, runner, _, _, target, _ = environment

    with pytest.raises(RenderError):
        composer.compose(
            (),
            target,
            profile=OutputProfile(),
        )

    runner.run.assert_not_called()

    assert not target.exists()
    assert_clean(target)


def test_existing_destination(environment):

    composer, runner, _, clips, target, _ = environment

    target.write_bytes(b"existing")

    with pytest.raises(OutputExistsError):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
        )

    assert target.read_bytes() == b"existing"
    runner.run.assert_not_called()

    assert_clean(target)


@pytest.mark.parametrize(
    "kind",
    ["relative", "missing", "directory", "wrong-extension"],
)
def test_invalid_source(environment, kind):

    composer, runner, _, _, target, _ = environment

    if kind == "relative":
        path = Path("relative.mkv")

    elif kind == "missing":
        path = target.parent / "missing.mkv"

    elif kind == "directory":
        path = target.parent / "directory.mkv"
        path.mkdir()

    else:
        path = target.parent / "invalid.mp4"
        path.write_bytes(b"invalid")

    with pytest.raises(RenderError):
        composer.compose(
            (CompositionClip(path, 24),),
            target,
            profile=OutputProfile(),
        )

    runner.run.assert_not_called()

    assert not target.exists()
    assert_clean(target)


@pytest.mark.parametrize(
    "kind",
    ["relative", "wrong-extension", "missing-parent", "file-parent"],
)
def test_invalid_output(environment, kind):

    composer, runner, _, clips, target, _ = environment

    if kind == "relative":
        destination = Path("relative.mp4")

    elif kind == "wrong-extension":
        destination = target.with_suffix(".mkv")

    elif kind == "missing-parent":
        destination = target.parent / "missing" / "film.mp4"

    else:
        parent = target.parent / "not-directory"
        parent.write_bytes(b"file")
        destination = parent / "film.mp4"

    with pytest.raises(RenderError):
        composer.compose(
            clips,
            destination,
            profile=OutputProfile(),
        )

    runner.run.assert_not_called()


@pytest.mark.parametrize(
    "stage",
    [
        "validate_sources",
        "validate_uncorrected",
        "verify",
    ],
)
def test_verification_failure(environment, stage):

    composer, _, verifier, clips, target, _ = environment

    getattr(verifier, stage).side_effect = MediaValidationError("Verification failed.")

    with pytest.raises(MediaValidationError):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
        )

    assert not target.exists()
    assert_clean(target)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ProcessExecutionError, RenderError),
        (ProcessTimeoutError, ProcessTimeoutError),
        (ProcessCancelledError, ProcessCancelledError),
    ],
)
def test_process_failure(environment, error, expected):

    composer, runner, _, clips, target, _ = environment

    runner.run.side_effect = error("Test process failure.")

    with pytest.raises(expected):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
        )

    assert not target.exists()
    assert_clean(target)


def test_pre_cancelled(environment):

    composer, runner, verifier, clips, target, _ = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
            cancel_event=event,
        )

    runner.run.assert_not_called()
    verifier.validate_sources.assert_not_called()

    assert not target.exists()
    assert_clean(target)


@pytest.mark.parametrize(
    "stage",
    [
        "validate_sources",
        "validate_uncorrected",
        "verify",
    ],
)
def test_cancellation_between_stages(environment, stage):

    composer, _, verifier, clips, target, _ = environment

    event = Event()

    def cancel(*args, **kwargs):
        event.set()

    getattr(verifier, stage).side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
            cancel_event=event,
        )

    assert not target.exists()
    assert_clean(target)


def test_publication_collision(environment):

    composer, _, verifier, clips, target, _ = environment

    def collide(*args, **kwargs):
        target.write_bytes(b"concurrent-output")

    verifier.verify.side_effect = collide

    with pytest.raises(OutputExistsError):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
        )

    assert target.read_bytes() == b"concurrent-output"
    assert_clean(target)


def test_hard_link_failure(environment, monkeypatch):

    composer, _, _, clips, target, _ = environment

    monkeypatch.setattr(
        "ai_film_studio.infrastructure.video_composer.os.link",
        Mock(side_effect=OSError("Hard link unavailable.")),
    )

    with pytest.raises(RenderError):
        composer.compose(
            clips,
            target,
            profile=OutputProfile(),
        )

    assert not target.exists()
    assert_clean(target)


def test_known_pcm_warning_allowed(environment):

    composer, runner, _, _, _, _ = environment

    runner.run.side_effect = None

    runner.run.return_value = ProcessResult(
        ("ffmpeg",),
        0,
        "",
        "[aist#0:1/pcm_s16le @ 0000018c7ade5c80] Guessed Channel Layout: stereo",
        0.01,
    )

    composer._execute(
        [],
        None,
        stage="Concat",
        allow_pcm_layout_warning=True,
    )


@pytest.mark.parametrize(
    ("returncode", "stderr", "allow_warning"),
    [
        (1, "", True),
        (0, "Non-monotonous DTS", True),
        (0, "Guessed Channel Layout: stereo", True),
        (
            0,
            "[aist#0:1/pcm_s16le @ abc123] Guessed Channel Layout: stereo",
            False,
        ),
        (
            0,
            "[aist#0:1/pcm_s16le @ abc123] Guessed Channel Layout: stereo\nUnexpected warning",
            True,
        ),
    ],
)
def test_unexpected_diagnostics_rejected(
    environment,
    returncode,
    stderr,
    allow_warning,
):

    composer, runner, _, _, _, _ = environment

    runner.run.side_effect = None

    runner.run.return_value = ProcessResult(
        ("ffmpeg",),
        returncode,
        "",
        stderr,
        0.01,
    )

    with pytest.raises(RenderError):
        composer._execute(
            [],
            None,
            stage="Test stage",
            allow_pcm_layout_warning=allow_warning,
        )


@pytest.mark.parametrize(
    "frames",
    [
        [1],
        [1, 1, 1],
        [1] * 24,
        [1, 120, 2, 120, 13],
        [1, 2, 13] * 8,
        [240] * 6,
        [1] * 14400,
    ],
)
def test_manifest_exact_cumulative_boundaries(
    environment,
    tmp_path,
    frames,
):

    composer = environment[0]

    clips = tuple(
        CompositionClip(
            tmp_path / f"shot-{index:06d}.mkv",
            count,
        )
        for index, count in enumerate(frames)
    )

    manifest = composer._write_manifest(
        clips,
        tmp_path,
        None,
    )

    raw = manifest.read_bytes()

    assert b"\r" not in raw

    lines = raw.decode("ascii").splitlines()

    assert lines[0] == "ffconcat version 1.0"
    assert len(lines) == 1 + len(clips) * 2

    cumulative = Fraction(0)
    total_frames = 0

    for index, count in enumerate(frames):
        assert lines[index * 2 + 1] == (f"file 'shot-{index:06d}.mkv'")

        duration = Fraction(lines[index * 2 + 2].split()[1])

        assert duration > 0

        cumulative += duration
        total_frames += count

        assert abs(cumulative - Fraction(total_frames, 24)) <= Fraction(1, 2000000)


def test_unsafe_manifest_filename(environment, tmp_path):

    composer = environment[0]

    clips = (
        CompositionClip(
            tmp_path / "unexpected.mkv",
            24,
        ),
    )

    with pytest.raises(RenderError):
        composer._write_manifest(
            clips,
            tmp_path,
            None,
        )


def test_manifest_cancellation(environment, tmp_path):

    composer = environment[0]

    event = Event()
    event.set()

    clips = (
        CompositionClip(
            tmp_path / "shot-000000.mkv",
            24,
        ),
    )

    with pytest.raises(ProcessCancelledError):
        composer._write_manifest(
            clips,
            tmp_path,
            event,
        )


def test_staging_cancellation(environment, tmp_path):

    composer, _, _, clips, _, _ = environment

    workspace = tmp_path / "staging"
    workspace.mkdir()

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        composer._stage(
            clips,
            workspace,
            event,
        )

    assert not list(workspace.iterdir())


def test_cancellation_and_timeout_propagation(environment):

    composer, runner, verifier, clips, target, _ = environment

    event = Event()

    composer.compose(
        clips,
        target,
        profile=OutputProfile(),
        cancel_event=event,
    )

    for call in runner.run.call_args_list:
        assert call.kwargs["cancel_event"] is event
        assert call.kwargs["timeout"] == 120.0

    for method in (
        verifier.validate_sources,
        verifier.validate_uncorrected,
        verifier.verify,
    ):
        assert method.call_args.kwargs["cancel_event"] is event
