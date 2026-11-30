"""Unit tests for local static shot rendering."""

from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.ports import (
    MediaDecodeValidator,
    MediaProbe,
    VideoRenderer,
)
from ai_film_studio.domain.enums import CameraMotion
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
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.process_runner import (
    ProcessResult,
    ProcessRunner,
)
from ai_film_studio.infrastructure.shot_renderer import (
    FFmpegShotRenderer,
)


@pytest.fixture
def image_path(tmp_path: Path) -> Path:
    path = tmp_path / "image.png"
    path.write_bytes(b"image-fixture")
    return path


@pytest.fixture
def shot() -> Shot:
    return Shot(
        shot_id="shot-001",
        image_path="image.png",
        duration_frames=24,
    )


@pytest.fixture
def runner() -> Mock:
    provider = Mock(spec=ProcessRunner)

    def execute(
        executable: Path,
        arguments: list[str],
        **kwargs: object,
    ) -> ProcessResult:
        Path(arguments[-1]).write_bytes(b"rendered-video")

        return ProcessResult(
            command=(str(executable), *arguments),
            returncode=0,
            stdout="",
            stderr="",
            elapsed_seconds=0.1,
        )

    provider.run.side_effect = execute
    return provider


@pytest.fixture
def probe(tmp_path: Path) -> Mock:
    provider = Mock(spec=MediaProbe)

    provider.inspect.return_value = MediaMetadata(
        path=tmp_path / "shot.mkv",
        format_names=("matroska", "webm"),
        streams=(
            StreamMetadata(
                index=0,
                codec_type="video",
                codec_name="h264",
                width=1920,
                height=1080,
                pixel_format="yuv420p",
                average_frame_rate=Fraction(24),
                counted_frame_count=24,
            ),
        ),
    )

    return provider


@pytest.fixture
def decoder() -> Mock:
    return Mock(spec=MediaDecodeValidator)


@pytest.fixture
def renderer(
    tmp_path: Path,
    runner: Mock,
    probe: Mock,
    decoder: Mock,
) -> FFmpegShotRenderer:
    return FFmpegShotRenderer(
        tmp_path / "ffmpeg.exe",
        runner,
        probe,
        decoder,
        timeout=45,
    )


def test_static_render(
    renderer: FFmpegShotRenderer,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    probe: Mock,
    decoder: Mock,
) -> None:
    provider: VideoRenderer = renderer
    output = tmp_path / "result.mkv"

    result = provider.render(
        shot,
        image_path,
        output,
        profile=OutputProfile(),
    )

    assert result == output
    assert output.read_bytes() == b"rendered-video"
    assert probe.inspect.call_args.kwargs["count_frames"] is True
    decoder.validate.assert_called_once()

    assert set(tmp_path.iterdir()) == {
        image_path,
        output,
    }


def test_render_arguments(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    renderer.render(
        shot,
        image_path,
        tmp_path / "result.mkv",
        profile=OutputProfile(crf=18, preset="medium"),
    )

    arguments = runner.run.call_args.args[1]

    assert "-n" in arguments
    assert "-an" in arguments
    assert "-frames:v" in arguments
    assert arguments[arguments.index("-frames:v") + 1] == "24"
    assert arguments[arguments.index("-crf") + 1] == "18"
    assert arguments[arguments.index("-preset") + 1] == "medium"
    assert arguments[arguments.index("-c:v") + 1] == "libx264"

    video_filter = arguments[arguments.index("-vf") + 1]

    assert "force_original_aspect_ratio=increase" in video_filter
    assert "crop=1920:1080" in video_filter
    assert "setsar=1" in video_filter
    assert "out_range=tv" in video_filter
    assert "setparams=range=tv" in video_filter

    assert arguments[arguments.index("-color_range") + 1] == "tv"
    assert arguments[arguments.index("-protocol_whitelist") + 1] == "file"
    assert arguments[arguments.index("-format_whitelist") + 1] == "png_pipe"
    assert arguments[arguments.index("-f") + 1] == "png_pipe"
    assert arguments[arguments.index("-loop") + 1] == "1"
    assert "-pattern_type" not in arguments

    staged_input = Path(arguments[arguments.index("-i") + 1])

    assert staged_input.name == "input.png"
    assert staged_input != image_path
    assert not staged_input.exists()

    assert runner.run.call_args.kwargs["timeout"] == 45


def test_existing_output_preserved(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    output = tmp_path / "result.mkv"
    output.write_bytes(b"existing-content")

    with pytest.raises(OutputExistsError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert output.read_bytes() == b"existing-content"
    runner.run.assert_not_called()


def test_render_failure_cleans_temporary_files(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    def fail(
        executable: Path,
        arguments: list[str],
        **kwargs: object,
    ) -> ProcessResult:
        Path(arguments[-1]).write_bytes(b"partial-video")
        raise ProcessExecutionError("Encoding failed.")

    runner.run.side_effect = fail

    output = tmp_path / "result.mkv"

    with pytest.raises(RenderError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    assert set(tmp_path.iterdir()) == {image_path}


def test_metadata_failure_prevents_publication(
    renderer: FFmpegShotRenderer,
    probe: Mock,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    probe.inspect.side_effect = MediaValidationError("Invalid metadata.")

    output = tmp_path / "result.mkv"

    with pytest.raises(MediaValidationError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    assert set(tmp_path.iterdir()) == {image_path}

    decoder.validate.assert_not_called()


def test_decode_failure_prevents_publication(
    renderer: FFmpegShotRenderer,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    decoder.validate.side_effect = MediaValidationError("Corrupted video.")

    output = tmp_path / "result.mkv"

    with pytest.raises(MediaValidationError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    assert set(tmp_path.iterdir()) == {image_path}


@pytest.mark.parametrize(
    "error_type",
    [ProcessTimeoutError, ProcessCancelledError],
)
def test_control_errors_preserved(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    error_type: type[ProcessExecutionError],
) -> None:
    runner.run.side_effect = error_type("Stopped.")

    output = tmp_path / "result.mkv"

    with pytest.raises(error_type):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    assert set(tmp_path.iterdir()) == {image_path}


def test_pre_cancelled_render(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        renderer.render(
            shot,
            image_path,
            tmp_path / "result.mkv",
            profile=OutputProfile(),
            cancel_event=event,
        )

    runner.run.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "hevc"),
        ("width", 1280),
        ("height", 720),
        ("pixel_format", "yuvj420p"),
        ("average_frame_rate", Fraction(30)),
        ("counted_frame_count", 23),
        ("counted_frame_count", 25),
        ("counted_frame_count", None),
    ],
)
def test_invalid_render_metadata_rejected(
    renderer: FFmpegShotRenderer,
    probe: Mock,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    metadata = probe.inspect.return_value

    invalid_stream = replace(
        metadata.video_streams[0],
        **{field: value},
    )

    probe.inspect.return_value = replace(
        metadata,
        streams=(invalid_stream,),
    )

    output = tmp_path / "result.mkv"

    with pytest.raises(MediaValidationError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    assert set(tmp_path.iterdir()) == {image_path}

    decoder.validate.assert_not_called()


def test_invalid_container_rejected(
    renderer: FFmpegShotRenderer,
    probe: Mock,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    probe.inspect.return_value = replace(
        probe.inspect.return_value,
        format_names=("mov", "mp4"),
    )

    output = tmp_path / "result.mkv"

    with pytest.raises(MediaValidationError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    decoder.validate.assert_not_called()


def test_unexpected_audio_stream_rejected(
    renderer: FFmpegShotRenderer,
    probe: Mock,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    metadata = probe.inspect.return_value

    probe.inspect.return_value = replace(
        metadata,
        streams=(
            *metadata.streams,
            StreamMetadata(
                index=1,
                codec_type="audio",
                codec_name="aac",
            ),
        ),
    )

    output = tmp_path / "result.mkv"

    with pytest.raises(MediaValidationError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert not output.exists()
    decoder.validate.assert_not_called()


def test_output_created_during_render_is_preserved(
    renderer: FFmpegShotRenderer,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    output = tmp_path / "result.mkv"

    def create_conflicting_output(
        path: Path,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        output.write_bytes(b"existing-output")

    decoder.validate.side_effect = create_conflicting_output

    with pytest.raises(OutputExistsError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
        )

    assert output.read_bytes() == b"existing-output"
    assert set(tmp_path.iterdir()) == {
        image_path,
        output,
    }


def test_cancellation_before_publication(
    renderer: FFmpegShotRenderer,
    decoder: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    event = Event()
    output = tmp_path / "result.mkv"

    def cancel_after_decode(
        path: Path,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        event.set()

    decoder.validate.side_effect = cancel_after_decode

    with pytest.raises(ProcessCancelledError):
        renderer.render(
            shot,
            image_path,
            output,
            profile=OutputProfile(),
            cancel_event=event,
        )

    assert not output.exists()
    assert set(tmp_path.iterdir()) == {image_path}


def test_source_is_staged_without_modification(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
) -> None:
    original = image_path.read_bytes()
    output = tmp_path / "result.mkv"

    def execute(
        executable: Path,
        arguments: list[str],
        **kwargs: object,
    ) -> ProcessResult:
        staged = Path(arguments[arguments.index("-i") + 1])

        assert staged != image_path
        assert staged.name == "input.png"
        assert staged.read_bytes() == original

        Path(arguments[-1]).write_bytes(b"rendered-video")

        return ProcessResult(
            command=(str(executable), *arguments),
            returncode=0,
            stdout="",
            stderr="",
            elapsed_seconds=0.1,
        )

    runner.run.side_effect = execute

    renderer.render(
        shot,
        image_path,
        output,
        profile=OutputProfile(),
    )

    assert image_path.read_bytes() == original
    assert set(tmp_path.iterdir()) == {
        image_path,
        output,
    }


@pytest.mark.parametrize(
    ("motion", "expression"),
    [
        ("zoom_in", "1+0.15*"),
        ("zoom_out", "1.15-0.15*"),
    ],
)
def test_zoom_render_arguments(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    motion: str,
    expression: str,
) -> None:
    animated_shot = Shot(
        shot_id=shot.shot_id,
        image_path=shot.image_path,
        duration_frames=24,
        camera_motion=CameraMotion(motion),
    )

    renderer.render(
        animated_shot,
        image_path,
        tmp_path / "zoom.mkv",
        profile=OutputProfile(),
    )

    arguments = runner.run.call_args.args[1]
    video_filter = arguments[arguments.index("-vf") + 1]

    assert "scale=7680:4320:" in video_filter
    assert "crop=7680:4320" in video_filter
    assert "zoompan=" in video_filter
    assert expression in video_filter
    assert "(on/23)" in video_filter
    assert "x='iw/2-iw/zoom/2'" in video_filter
    assert "y='ih/2-ih/zoom/2'" in video_filter
    assert "d=24:s=1920x1080:fps=24" in video_filter
    assert "setparams=range=tv" in video_filter
    assert arguments[arguments.index("-loop") + 1] == "0"
    assert arguments[arguments.index("-frames:v") + 1] == "24"


@pytest.mark.parametrize(
    "motion",
    ["zoom_in", "zoom_out"],
)
def test_single_frame_zoom_uses_static_filter(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    probe: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    motion: str,
) -> None:
    single_frame_shot = Shot(
        shot_id=shot.shot_id,
        image_path=shot.image_path,
        duration_frames=1,
        camera_motion=CameraMotion(motion),
    )

    metadata = probe.inspect.return_value

    probe.inspect.return_value = replace(
        metadata,
        streams=(
            replace(
                metadata.video_streams[0],
                counted_frame_count=1,
            ),
        ),
    )

    renderer.render(
        single_frame_shot,
        image_path,
        tmp_path / "single-frame.mkv",
        profile=OutputProfile(),
    )

    arguments = runner.run.call_args.args[1]
    video_filter = arguments[arguments.index("-vf") + 1]

    assert "zoompan=" not in video_filter
    assert "scale=1920:1080:" in video_filter
    assert "crop=1920:1080" in video_filter
    assert arguments[arguments.index("-loop") + 1] == "1"
    assert arguments[arguments.index("-frames:v") + 1] == "1"


@pytest.mark.parametrize(
    ("motion", "x_prefix"),
    [
        ("pan_left", "(iw-iw/zoom)*(1-"),
        ("pan_right", "(iw-iw/zoom)*"),
    ],
)
def test_pan_render_arguments(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    motion: str,
    x_prefix: str,
) -> None:
    animated_shot = Shot(
        shot_id=shot.shot_id,
        image_path=shot.image_path,
        duration_frames=24,
        camera_motion=CameraMotion(motion),
    )

    renderer.render(
        animated_shot,
        image_path,
        tmp_path / "pan.mkv",
        profile=OutputProfile(),
    )

    arguments = runner.run.call_args.args[1]
    video_filter = arguments[arguments.index("-vf") + 1]

    assert "scale=7680:4320:" in video_filter
    assert "crop=7680:4320" in video_filter
    assert "zoompan=z='1.15'" in video_filter

    progress = "(on/23)"
    eased = f"({progress}*{progress}*(3-2*{progress}))"

    if motion == "pan_left":
        expected_x = f"{x_prefix}{eased})"
    else:
        expected_x = f"{x_prefix}{eased}"

    assert f"x='{expected_x}':" in video_filter
    assert "y='ih/2-ih/zoom/2'" in video_filter
    assert "d=24:s=1920x1080:fps=24" in video_filter
    assert "setparams=range=tv" in video_filter

    assert arguments[arguments.index("-loop") + 1] == "0"
    assert arguments[arguments.index("-frames:v") + 1] == "24"


@pytest.mark.parametrize(
    "motion",
    ["pan_left", "pan_right"],
)
def test_single_frame_pan_uses_static_filter(
    renderer: FFmpegShotRenderer,
    runner: Mock,
    probe: Mock,
    shot: Shot,
    image_path: Path,
    tmp_path: Path,
    motion: str,
) -> None:
    single_frame_shot = Shot(
        shot_id=shot.shot_id,
        image_path=shot.image_path,
        duration_frames=1,
        camera_motion=CameraMotion(motion),
    )

    metadata = probe.inspect.return_value

    probe.inspect.return_value = replace(
        metadata,
        streams=(
            replace(
                metadata.video_streams[0],
                counted_frame_count=1,
            ),
        ),
    )

    renderer.render(
        single_frame_shot,
        image_path,
        tmp_path / "single-pan.mkv",
        profile=OutputProfile(),
    )

    arguments = runner.run.call_args.args[1]
    video_filter = arguments[arguments.index("-vf") + 1]

    assert "zoompan=" not in video_filter
    assert "scale=1920:1080:" in video_filter
    assert "crop=1920:1080" in video_filter
    assert arguments[arguments.index("-loop") + 1] == "1"
    assert arguments[arguments.index("-frames:v") + 1] == "1"
