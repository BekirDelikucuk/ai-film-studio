"""Verify bounded static rendering geometry."""

from fractions import Fraction

import pytest
from PIL import Image

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.decode_validator import (
    FFmpegDecodeValidator,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegDiscovery
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import FFmpegShotRenderer


@pytest.fixture
def components():
    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()
    probe = FFprobeAdapter(tools.ffprobe, runner)
    decoder = FFmpegDecodeValidator(tools.ffmpeg, runner)

    renderer = FFmpegShotRenderer(
        tools.ffmpeg,
        runner,
        probe,
        decoder,
    )

    return renderer, probe


@pytest.mark.parametrize(
    ("width", "height"),
    [
        (4096, 64),
        (64, 4096),
        (640, 360),
        (360, 640),
        (512, 512),
        (641, 359),
        (359, 641),
        (1, 1),
    ],
)
@pytest.mark.parametrize(
    ("motion", "frames"),
    [
        (CameraMotion.STATIC, 12),
        (CameraMotion.ZOOM_IN, 1),
    ],
)
def test_static_geometry(
    components,
    tmp_path,
    width,
    height,
    motion,
    frames,
):
    renderer, probe = components

    source = tmp_path / "image.png"
    target = tmp_path / "complete.mkv"

    image = Image.new(
        "RGB",
        (width, height),
        (100, 130, 160),
    )

    image.save(source)

    original = source.read_bytes()

    shot = Shot(
        shot_id="static-geometry",
        image_path=source.name,
        duration_frames=frames,
        camera_motion=motion,
    )

    result = renderer.render(
        shot,
        source,
        target,
        profile=OutputProfile(),
    )

    assert result == target

    metadata = probe.inspect(
        target,
        count_frames=True,
    )

    assert metadata.stream_count == 1

    video = metadata.video_streams[0]

    assert video.width == 1920
    assert video.height == 1080
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == Fraction(24)
    assert video.counted_frame_count == frames

    assert source.read_bytes() == original

    assert not list(tmp_path.glob(".shot-render-*"))
