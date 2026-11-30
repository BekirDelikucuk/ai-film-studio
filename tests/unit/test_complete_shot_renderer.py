"""Unit tests for complete audiovisual shot rendering."""

from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.ports import CompleteShotRenderer
from ai_film_studio.domain.errors import (
    AssetValidationError,
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.complete_shot_renderer import (
    FFmpegCompleteShotRenderer,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult


@pytest.fixture
def shot() -> Shot:
    return Shot(
        shot_id="test-shot",
        image_path="image.png",
        duration_frames=24,
    )


@pytest.fixture
def dependencies() -> dict[str, Mock]:

    runner = Mock()
    video = Mock()
    audio = Mock()
    verifier = Mock()

    def normalize(source, output, **kwargs):
        output.write_bytes(b"normalized-audio")
        return output

    def render(shot, image, output, **kwargs):
        output.write_bytes(b"rendered-video")
        return output

    def mux(executable, arguments, **kwargs):
        Path(arguments[-1]).write_bytes(b"complete-shot")
        return ProcessResult(
            tuple([str(executable), *arguments]),
            0,
            "",
            "",
            0.01,
        )

    audio.normalize.side_effect = normalize
    video.render.side_effect = render
    runner.run.side_effect = mux

    return {
        "runner": runner,
        "video": video,
        "audio": audio,
        "verifier": verifier,
    }


@pytest.fixture
def renderer(
    tmp_path: Path,
    dependencies: dict[str, Mock],
) -> CompleteShotRenderer:

    return FFmpegCompleteShotRenderer(
        tmp_path / "ffmpeg.exe",
        dependencies["runner"],
        dependencies["video"],
        dependencies["audio"],
        dependencies["verifier"],
        timeout=45,
    )


def assert_clean(tmp_path: Path) -> None:
    assert not list(tmp_path.glob(".complete-shot-*"))


def render_shot(
    renderer: CompleteShotRenderer,
    shot: Shot,
    tmp_path: Path,
    *,
    cancel_event: Event | None = None,
) -> Path:

    return renderer.render(
        shot,
        tmp_path / "image.png",
        None,
        tmp_path / "complete.mkv",
        profile=OutputProfile(),
        cancel_event=cancel_event,
    )


def test_successful_publication(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    target = render_shot(renderer, shot, tmp_path)

    assert target == tmp_path / "complete.mkv"
    assert target.read_bytes() == b"complete-shot"

    dependencies["audio"].normalize.assert_called_once()
    dependencies["video"].render.assert_called_once()
    dependencies["runner"].run.assert_called_once()
    dependencies["verifier"].verify.assert_called_once()

    assert_clean(tmp_path)


def test_sequential_processing(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    manager = Mock()

    manager.attach_mock(dependencies["audio"].normalize, "audio")
    manager.attach_mock(dependencies["video"].render, "video")
    manager.attach_mock(dependencies["runner"].run, "mux")
    manager.attach_mock(dependencies["verifier"].verify, "verify")

    render_shot(renderer, shot, tmp_path)

    assert [call[0] for call in manager.mock_calls] == [
        "audio",
        "video",
        "mux",
        "verify",
    ]


def test_mux_arguments(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    render_shot(renderer, shot, tmp_path)

    call = dependencies["runner"].run.call_args
    arguments = call.args[1]

    assert "-shortest" not in arguments
    assert "-n" in arguments

    assert arguments[arguments.index("-c:v") + 1] == "copy"
    assert arguments[arguments.index("-c:a") + 1] == "copy"

    assert arguments.count("-protocol_whitelist") == 2

    assert call.kwargs["timeout"] == 45


def test_existing_output_preserved(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    target = tmp_path / "complete.mkv"
    target.write_bytes(b"existing")

    with pytest.raises(OutputExistsError):
        render_shot(renderer, shot, tmp_path)

    assert target.read_bytes() == b"existing"
    dependencies["audio"].normalize.assert_not_called()

    assert_clean(tmp_path)


@pytest.mark.parametrize(
    "kind",
    ["relative", "wrong-extension", "missing-parent"],
)
def test_invalid_output(
    renderer,
    dependencies,
    shot,
    tmp_path,
    kind,
):
    paths = {
        "relative": Path("complete.mkv"),
        "wrong-extension": tmp_path / "complete.mp4",
        "missing-parent": tmp_path / "missing" / "complete.mkv",
    }

    with pytest.raises(RenderError):
        renderer.render(
            shot,
            tmp_path / "image.png",
            None,
            paths[kind],
            profile=OutputProfile(),
        )

    dependencies["audio"].normalize.assert_not_called()
    assert_clean(tmp_path)


def test_audio_declaration_missing_path(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    declared = shot.model_copy(update={"audio_path": "voice.wav"})

    with pytest.raises(RenderError, match="disagree"):
        render_shot(renderer, declared, tmp_path)

    dependencies["audio"].normalize.assert_not_called()


def test_audio_path_without_declaration(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    with pytest.raises(RenderError, match="disagree"):
        renderer.render(
            shot,
            tmp_path / "image.png",
            tmp_path / "voice.wav",
            tmp_path / "complete.mkv",
            profile=OutputProfile(),
        )

    dependencies["audio"].normalize.assert_not_called()


def test_audio_failure_stops_video(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    dependencies["audio"].normalize.side_effect = AssetValidationError("Invalid audio")

    with pytest.raises(AssetValidationError):
        render_shot(renderer, shot, tmp_path)

    dependencies["video"].render.assert_not_called()
    dependencies["runner"].run.assert_not_called()
    dependencies["verifier"].verify.assert_not_called()

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


def test_video_failure_stops_mux(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    dependencies["video"].render.side_effect = RenderError("Video failure")

    with pytest.raises(RenderError):
        render_shot(renderer, shot, tmp_path)

    dependencies["runner"].run.assert_not_called()
    dependencies["verifier"].verify.assert_not_called()

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (ProcessExecutionError, RenderError),
        (ProcessTimeoutError, ProcessTimeoutError),
        (ProcessCancelledError, ProcessCancelledError),
    ],
)
def test_mux_failure(
    renderer,
    dependencies,
    shot,
    tmp_path,
    failure,
    expected,
):
    dependencies["runner"].run.side_effect = failure("Mux failure")

    with pytest.raises(expected):
        render_shot(renderer, shot, tmp_path)

    dependencies["verifier"].verify.assert_not_called()

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [(1, ""), (0, "unexpected error")],
)
def test_mux_result_rejected(
    renderer,
    dependencies,
    shot,
    tmp_path,
    returncode,
    stderr,
):
    dependencies["runner"].run.side_effect = None

    dependencies["runner"].run.return_value = ProcessResult(
        ("ffmpeg",),
        returncode,
        "",
        stderr,
        0.01,
    )

    with pytest.raises(RenderError):
        render_shot(renderer, shot, tmp_path)

    dependencies["verifier"].verify.assert_not_called()

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


def test_verification_failure_prevents_publication(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    dependencies["verifier"].verify.side_effect = MediaValidationError("Integrity mismatch")

    with pytest.raises(MediaValidationError):
        render_shot(renderer, shot, tmp_path)

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


def test_pre_cancelled(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        render_shot(
            renderer,
            shot,
            tmp_path,
            cancel_event=event,
        )

    dependencies["audio"].normalize.assert_not_called()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    ("component", "method"),
    [
        ("audio", "normalize"),
        ("video", "render"),
        ("runner", "run"),
        ("verifier", "verify"),
    ],
)
def test_cancellation_between_stages(
    renderer,
    dependencies,
    shot,
    tmp_path,
    component,
    method,
):
    event = Event()

    mocked = getattr(dependencies[component], method)
    original = mocked.side_effect

    def cancel_after_stage(*args, **kwargs):
        result = original(*args, **kwargs) if original is not None else None
        event.set()
        return result

    mocked.side_effect = cancel_after_stage

    with pytest.raises(ProcessCancelledError):
        render_shot(
            renderer,
            shot,
            tmp_path,
            cancel_event=event,
        )

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


def test_output_collision_before_publication(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    target = tmp_path / "complete.mkv"

    def create_collision(*args, **kwargs):
        target.write_bytes(b"external-output")

    dependencies["verifier"].verify.side_effect = create_collision

    with pytest.raises(OutputExistsError):
        render_shot(renderer, shot, tmp_path)

    assert target.read_bytes() == b"external-output"
    assert_clean(tmp_path)


def test_publication_os_error(
    renderer,
    dependencies,
    shot,
    tmp_path,
    monkeypatch,
):
    def fail_link(*args, **kwargs):
        raise OSError("Hard link unavailable")

    monkeypatch.setattr(
        "ai_film_studio.infrastructure.complete_shot_renderer.os.link",
        fail_link,
    )

    with pytest.raises(RenderError):
        render_shot(renderer, shot, tmp_path)

    assert not (tmp_path / "complete.mkv").exists()
    assert_clean(tmp_path)


def test_cancel_event_propagation(
    renderer,
    dependencies,
    shot,
    tmp_path,
):
    event = Event()

    render_shot(
        renderer,
        shot,
        tmp_path,
        cancel_event=event,
    )

    for component, method in [
        ("audio", "normalize"),
        ("video", "render"),
        ("runner", "run"),
        ("verifier", "verify"),
    ]:
        call = getattr(
            dependencies[component],
            method,
        ).call_args

        assert call.kwargs["cancel_event"] is event
