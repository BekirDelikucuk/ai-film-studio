"""Real production rendering through the application composition root."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.bootstrap import (
    build_inspection_dependencies,
    build_render_dependencies,
    build_validation_dependencies,
)
from ai_film_studio.config import (
    ApplicationSettings,
    TimeoutSettings,
)
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
    Storyboard,
)
from ai_film_studio.domain.render_request import RenderRequest
from ai_film_studio.infrastructure.cache_keys import hash_file


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()

    assets = root / "assets"
    assets.mkdir()

    shots = []

    for index in range(1, 3):
        filename = f"shot-{index:03d}.png"

        image = Image.new(
            "RGB",
            (640, 360),
            (50 * index, 90, 130),
        )

        draw = ImageDraw.Draw(image)

        draw.rectangle(
            (70, 60, 400, 280),
            fill=(220, 180, 90),
        )

        draw.text(
            (40, 310),
            f"FACTORY TEST SHOT {index}",
            fill=(255, 255, 255),
        )

        image.save(assets / filename)

        shots.append(
            Shot(
                shot_id=f"shot-{index:03d}",
                image_path=f"assets/{filename}",
                duration_frames=24,
                camera_motion=("static" if index == 1 else "zoom_in"),
            )
        )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="factory-integration",
        title="Production Factory Test",
        shots=tuple(shots),
    )

    settings = ApplicationSettings(
        project_root=root,
        profile=OutputProfile(
            crf=18,
            preset="fast",
        ),
        timeouts=TimeoutSettings(
            probe_seconds=120,
            decode_seconds=120,
            render_seconds=120,
            composition_seconds=120,
        ),
    )

    return settings, storyboard


def test_real_validation_dependencies(project):
    settings, storyboard = project

    settings.output_root.mkdir()

    dependencies = build_validation_dependencies(settings)

    result = dependencies.storyboard_validator.validate(storyboard)

    assert len(result.shots) == 2
    assert result.storyboard.total_frames == 48

    assert not settings.cache_root.exists()

    assert all(shot.image_path.is_file() for shot in result.shots)


def test_real_factory_render_and_reuse(project):
    settings, storyboard = project

    dependencies = build_render_dependencies(settings)

    request = RenderRequest(
        storyboard=storyboard,
        output_path="cold.mp4",
        profile=settings.profile,
    )

    cold = dependencies.render_service.render(request)

    assert cold.job.status == RenderStatus.COMPLETED
    assert cold.total_frames == 48
    assert cold.total_shots == 2
    assert cold.cache_hits == 0
    assert cold.rendered_shots == 2

    cold_path = Path(cold.output_path)

    assert cold_path.is_file()

    assert cold_path == (settings.output_root / "cold.mp4")

    cold_hash = hash_file(cold_path)

    old_manifest = settings.jobs_root / cold.job.job_id / "manifest.json"

    old_manifest_bytes = old_manifest.read_bytes()

    # Construct a fresh application graph for the next attempt.
    restarted = build_render_dependencies(settings)

    warm_request = RenderRequest(
        storyboard=storyboard,
        output_path="warm.mp4",
        profile=settings.profile,
        previous_job_id=cold.job.job_id,
    )

    warm = restarted.render_service.render(warm_request)

    assert warm.job.status == RenderStatus.COMPLETED
    assert warm.cache_hits == 2
    assert warm.rendered_shots == 0
    assert warm.total_frames == 48

    assert warm.job.job_id != cold.job.job_id

    assert old_manifest.read_bytes() == (old_manifest_bytes)

    assert hash_file(cold_path) == cold_hash

    assert restarted.manifest_repository.load(warm.job.job_id) == warm.job

    # Inspection is built independently of project layout.
    inspection = build_inspection_dependencies(
        tools=settings.tools,
        timeouts=settings.timeouts,
    )

    for result in (cold, warm):
        output = Path(result.output_path)

        metadata = inspection.probe.inspect(
            output,
            count_frames=True,
        )

        assert metadata.stream_count == 2

        video = metadata.video_streams[0]
        audio = metadata.audio_streams[0]

        assert video.codec_name == "h264"
        assert video.width == 1920
        assert video.height == 1080
        assert video.pixel_format == "yuv420p"
        assert video.average_frame_rate == 24
        assert video.counted_frame_count == 48

        assert audio.codec_name == "aac"
        assert audio.sample_rate == 48000
        assert audio.channels == 2

        inspection.decoder.validate(output)

        assert not (settings.jobs_root / result.job.job_id / "workspace").exists()

    assert [item.cache_key for item in cold.job.artifacts] == [
        item.cache_key for item in warm.job.artifacts
    ]
