"""Integration tests for real static shot rendering."""

import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.domain.errors import DependencyError
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.decode_validator import (
    FFmpegDecodeValidator,
)
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
    FFmpegExecutables,
)
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import (
    FFmpegShotRenderer,
)


@pytest.fixture
def executables() -> FFmpegExecutables:
    try:
        return FFmpegDiscovery().discover()
    except DependencyError as exc:
        pytest.skip(f"Local FFmpeg unavailable: {exc}")


@pytest.fixture
def renderer(
    executables: FFmpegExecutables,
) -> FFmpegShotRenderer:
    runner = ProcessRunner()

    return FFmpegShotRenderer(
        executables.ffmpeg,
        runner,
        FFprobeAdapter(executables.ffprobe, runner),
        FFmpegDecodeValidator(executables.ffmpeg, runner),
    )


@pytest.mark.parametrize(
    ("filename", "width", "height", "frames"),
    [
        ("landscape.png", 1024, 768, 24),
        ("portrait.png", 768, 1024, 24),
        ("widescreen.jpg", 1280, 720, 24),
        ("single-frame.png", 640, 360, 1),
    ],
)
def test_real_static_render(
    renderer: FFmpegShotRenderer,
    executables: FFmpegExecutables,
    tmp_path: Path,
    filename: str,
    width: int,
    height: int,
    frames: int,
) -> None:
    image_path = tmp_path / filename
    output_path = tmp_path / "result.mkv"

    image = Image.new("RGB", (width, height), "blue")
    image.save(image_path)

    original = image_path.read_bytes()

    shot = Shot(
        shot_id="static-001",
        image_path=filename,
        duration_frames=frames,
    )

    result = renderer.render(
        shot,
        image_path,
        output_path,
        profile=OutputProfile(),
    )

    probe = FFprobeAdapter(
        executables.ffprobe,
        ProcessRunner(),
    )

    metadata = probe.inspect(
        result,
        count_frames=True,
    )

    assert result == output_path
    assert metadata.stream_count == 1

    video = metadata.video_streams[0]

    assert video.width == 1920
    assert video.height == 1080
    assert video.codec_name == "h264"
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == 24
    assert video.counted_frame_count == frames

    sar_result = ProcessRunner().run(
        executables.ffprobe,
        [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "matroska",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=sample_aspect_ratio,color_range,pix_fmt",
            "-of",
            "json",
            "-i",
            str(result),
        ],
        timeout=30,
    )

    sar_metadata = json.loads(sar_result.stdout)

    assert sar_metadata["streams"][0]["sample_aspect_ratio"] == "1:1"
    assert sar_metadata["streams"][0]["color_range"] == "tv"
    assert sar_metadata["streams"][0]["pix_fmt"] == "yuv420p"
    assert image_path.read_bytes() == original
    assert set(tmp_path.iterdir()) == {
        image_path,
        output_path,
    }


def test_center_crop_preserves_circle(
    renderer: FFmpegShotRenderer,
    executables: FFmpegExecutables,
    tmp_path: Path,
) -> None:
    image_path = tmp_path / "circle.png"
    output_path = tmp_path / "result.mkv"
    preview_path = tmp_path / "preview.png"

    image = Image.new(
        "RGB",
        (1024, 768),
        "black",
    )

    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (384, 256, 640, 512),
        fill="white",
    )

    image.save(image_path)

    shot = Shot(
        shot_id="geometry-001",
        image_path="circle.png",
        duration_frames=1,
    )

    renderer.render(
        shot,
        image_path,
        output_path,
        profile=OutputProfile(),
    )

    ProcessRunner().run(
        executables.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-protocol_whitelist",
            "file",
            "-i",
            str(output_path),
            "-frames:v",
            "1",
            str(preview_path),
        ],
        timeout=30,
    )

    with Image.open(preview_path) as preview:
        assert preview.size == (1920, 1080)

        mask = preview.convert("L").point(lambda value: 255 if value > 180 else 0)

        bounds = mask.getbbox()

    assert bounds is not None

    left, top, right, bottom = bounds

    circle_width = right - left
    circle_height = bottom - top

    center_x = (left + right) / 2
    center_y = (top + bottom) / 2

    assert abs(circle_width - circle_height) <= 4
    assert abs(circle_width - 480) <= 6
    assert abs(center_x - 960) <= 3
    assert abs(center_y - 540) <= 3


def test_pattern_filename_is_literal(
    renderer: FFmpegShotRenderer,
    executables: FFmpegExecutables,
    tmp_path: Path,
) -> None:
    source = tmp_path / "shot-%03d.jpg"
    other = tmp_path / "shot-001.jpg"
    output = tmp_path / "result.mkv"
    preview = tmp_path / "preview.png"

    Image.new("RGB", (640, 360), "red").save(source)
    Image.new("RGB", (640, 360), "blue").save(other)

    shot = Shot(
        shot_id="literal-image-001",
        image_path=source.name,
        duration_frames=24,
    )

    renderer.render(
        shot,
        source,
        output,
        profile=OutputProfile(),
    )

    ProcessRunner().run(
        executables.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-protocol_whitelist",
            "file",
            "-i",
            str(output),
            "-frames:v",
            "1",
            str(preview),
        ],
        timeout=30,
    )

    with Image.open(preview) as image:
        pixel = image.convert("RGB").getpixel((960, 540))

        assert isinstance(pixel, tuple)
        assert len(pixel) == 3

        red, green, blue = pixel

    assert red > 200
    assert green < 40
    assert blue < 40


@pytest.mark.parametrize(
    "motion",
    ["zoom_in", "zoom_out"],
)
@pytest.mark.parametrize(
    ("filename", "width", "height", "frames"),
    [
        ("landscape.png", 640, 360, 25),
        ("portrait.jpg", 480, 640, 25),
        ("single.png", 640, 360, 1),
        ("two-frames.png", 640, 360, 2),
    ],
)
def test_real_zoom_geometry(
    renderer: FFmpegShotRenderer,
    executables: FFmpegExecutables,
    tmp_path: Path,
    motion: str,
    filename: str,
    width: int,
    height: int,
    frames: int,
) -> None:
    import json

    from PIL import ImageDraw

    from ai_film_studio.domain.enums import CameraMotion
    from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter

    source = tmp_path / filename
    output = tmp_path / "zoom.mkv"

    image = Image.new("RGB", (width, height), "black")
    draw = ImageDraw.Draw(image)

    radius = width // 8

    draw.ellipse(
        (
            width // 2 - radius,
            height // 2 - radius,
            width // 2 + radius,
            height // 2 + radius,
        ),
        fill="white",
    )

    image.save(source)

    original = source.read_bytes()

    shot = Shot(
        shot_id="zoom-geometry",
        image_path=source.name,
        duration_frames=frames,
        camera_motion=CameraMotion(motion),
    )

    renderer.render(
        shot,
        source,
        output,
        profile=OutputProfile(),
    )

    runner = ProcessRunner()

    probe = FFprobeAdapter(
        executables.ffprobe,
        runner,
    )

    metadata = probe.inspect(
        output,
        count_frames=True,
    )

    assert metadata.stream_count == 1

    video = metadata.video_streams[0]

    assert video.width == 1920
    assert video.height == 1080
    assert video.average_frame_rate == 24
    assert video.counted_frame_count == frames
    assert video.codec_name == "h264"
    assert video.pixel_format == "yuv420p"

    raw = runner.run(
        executables.ffprobe,
        [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=sample_aspect_ratio,color_range",
            "-of",
            "json",
            str(output),
        ],
        timeout=30,
    )

    stream = json.loads(raw.stdout)["streams"][0]

    assert stream["sample_aspect_ratio"] == "1:1"
    assert stream["color_range"] == "tv"

    indices = sorted({0, (frames - 1) // 2, frames - 1})

    diameters = []

    for index in indices:
        preview = tmp_path / f"frame-{index}.png"

        runner.run(
            executables.ffmpeg,
            [
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-n",
                "-protocol_whitelist",
                "file",
                "-i",
                str(output),
                "-vf",
                f"select=eq(n\\,{index})",
                "-frames:v",
                "1",
                str(preview),
            ],
            timeout=30,
        )

        with Image.open(preview) as frame:
            mask = frame.convert("L").point([255 if value > 180 else 0 for value in range(256)])

            bounds = mask.getbbox()

        assert bounds is not None

        left, top, right, bottom = bounds

        measured_width = right - left
        measured_height = bottom - top

        center_x = (left + right) / 2
        center_y = (top + bottom) / 2

        assert abs(center_x - 960) <= 4
        assert abs(center_y - 540) <= 4

        assert abs(measured_width - measured_height) <= 5

        if frames == 1:
            expected_zoom = 1.0
        else:
            progress = index / (frames - 1)
            eased = progress * progress * (3 - 2 * progress)

            if motion == "zoom_in":
                expected_zoom = 1.0 + 0.15 * eased
            else:
                expected_zoom = 1.15 - 0.15 * eased

        expected_diameter = 480 * expected_zoom

        assert abs(measured_width - expected_diameter) <= 8

        diameters.append(measured_width)

    if frames > 1:
        if motion == "zoom_in":
            assert diameters == sorted(diameters)
            assert diameters[-1] > diameters[0]
        else:
            assert diameters == sorted(
                diameters,
                reverse=True,
            )
            assert diameters[-1] < diameters[0]

    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".shot-render-*"))


@pytest.mark.parametrize(
    ("width", "height"),
    [
        (4096, 64),
        (64, 4096),
    ],
)
@pytest.mark.parametrize(
    "motion",
    ["zoom_in", "zoom_out", "pan_left", "pan_right"],
)
def test_extreme_aspect_ratio_motion(
    renderer: FFmpegShotRenderer,
    executables: FFmpegExecutables,
    tmp_path: Path,
    width: int,
    height: int,
    motion: str,
) -> None:
    from ai_film_studio.domain.enums import CameraMotion
    from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter

    source = tmp_path / "extreme.png"
    output = tmp_path / "zoom.mkv"

    Image.new(
        "RGB",
        (width, height),
        "blue",
    ).save(source)

    original = source.read_bytes()

    shot = Shot(
        shot_id="extreme-aspect-ratio",
        image_path=source.name,
        duration_frames=12,
        camera_motion=CameraMotion(motion),
    )

    renderer.render(
        shot,
        source,
        output,
        profile=OutputProfile(),
    )

    probe = FFprobeAdapter(
        executables.ffprobe,
        ProcessRunner(),
    )

    metadata = probe.inspect(
        output,
        count_frames=True,
    )

    assert metadata.stream_count == 1

    video = metadata.video_streams[0]

    assert video.width == 1920
    assert video.height == 1080
    assert video.counted_frame_count == 12
    assert video.average_frame_rate == 24
    assert video.codec_name == "h264"
    assert video.pixel_format == "yuv420p"

    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".shot-render-*"))


@pytest.mark.parametrize(
    "motion",
    ["pan_left", "pan_right"],
)
@pytest.mark.parametrize(
    ("filename", "width", "height", "frames"),
    [
        ("landscape.png", 640, 360, 25),
        ("portrait.jpg", 480, 640, 25),
        ("single.png", 640, 360, 1),
        ("two-frames.png", 640, 360, 2),
    ],
)
def test_real_pan_geometry(
    renderer: FFmpegShotRenderer,
    executables: FFmpegExecutables,
    tmp_path: Path,
    motion: str,
    filename: str,
    width: int,
    height: int,
    frames: int,
) -> None:
    import json

    from PIL import ImageDraw

    from ai_film_studio.domain.enums import CameraMotion
    from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter

    source = tmp_path / filename
    output = tmp_path / "pan.mkv"

    image = Image.new("RGB", (width, height), "black")
    draw = ImageDraw.Draw(image)

    radius = width // 8

    draw.ellipse(
        (
            width // 2 - radius,
            height // 2 - radius,
            width // 2 + radius,
            height // 2 + radius,
        ),
        fill="white",
    )

    image.save(source)

    original = source.read_bytes()

    shot = Shot(
        shot_id="pan-geometry",
        image_path=source.name,
        duration_frames=frames,
        camera_motion=CameraMotion(motion),
    )

    renderer.render(
        shot,
        source,
        output,
        profile=OutputProfile(),
    )

    runner = ProcessRunner()
    probe = FFprobeAdapter(executables.ffprobe, runner)

    metadata = probe.inspect(
        output,
        count_frames=True,
    )

    assert metadata.stream_count == 1

    video = metadata.video_streams[0]

    assert video.width == 1920
    assert video.height == 1080
    assert video.average_frame_rate == 24
    assert video.counted_frame_count == frames
    assert video.codec_name == "h264"
    assert video.pixel_format == "yuv420p"

    raw = runner.run(
        executables.ffprobe,
        [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=sample_aspect_ratio,color_range",
            "-of",
            "json",
            str(output),
        ],
        timeout=30,
    )

    stream = json.loads(raw.stdout)["streams"][0]

    assert stream["sample_aspect_ratio"] == "1:1"
    assert stream["color_range"] == "tv"

    indices = sorted({0, (frames - 1) // 2, frames - 1})

    centers = []
    diameters = []

    for index in indices:
        preview = tmp_path / f"pan-frame-{index}.png"

        runner.run(
            executables.ffmpeg,
            [
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-n",
                "-protocol_whitelist",
                "file",
                "-i",
                str(output),
                "-vf",
                f"select=eq(n\\,{index})",
                "-frames:v",
                "1",
                str(preview),
            ],
            timeout=30,
        )

        with Image.open(preview) as frame:
            mask = frame.convert("L").point([255 if value > 180 else 0 for value in range(256)])

            bounds = mask.getbbox()

        assert bounds is not None

        left, top, right, bottom = bounds

        measured_width = right - left
        measured_height = bottom - top

        center_x = (left + right) / 2
        center_y = (top + bottom) / 2

        assert abs(center_y - 540) <= 5

        assert abs(measured_width - measured_height) <= 5

        if frames == 1:
            expected_center = 960.0
            expected_diameter = 480.0
        else:
            progress = index / (frames - 1)
            eased = progress * progress * (3 - 2 * progress)

            if motion == "pan_right":
                expected_center = 1104 - 288 * eased
            else:
                expected_center = 816 + 288 * eased

            expected_diameter = 552.0

        assert abs(center_x - expected_center) <= 6
        assert abs(measured_width - expected_diameter) <= 8

        centers.append(center_x)
        diameters.append(measured_width)

    assert max(diameters) - min(diameters) <= 5

    if frames > 1:
        if motion == "pan_right":
            assert centers == sorted(centers, reverse=True)
            assert centers[-1] < centers[0]
        else:
            assert centers == sorted(centers)
            assert centers[-1] > centers[0]

        displacement = abs(centers[-1] - centers[0])
        assert abs(displacement - 288) <= 8

    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".shot-render-*"))
