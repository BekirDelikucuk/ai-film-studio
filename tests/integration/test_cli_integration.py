"""Real local FFmpeg production through the Typer CLI."""

import json
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw
from typer.testing import CliRunner

from ai_film_studio.bootstrap import (
    build_inspection_dependencies,
)
from ai_film_studio.domain.errors import OutputExistsError
from ai_film_studio.infrastructure.cache_keys import hash_file
from ai_film_studio.interfaces.cli import app


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()

    assets = root / "assets"
    assets.mkdir()

    output = root / "output"
    output.mkdir()

    shots = []

    for index, motion in enumerate(
        ("static", "zoom_in", "pan_left"),
        start=1,
    ):
        filename = f"shot-{index:03d}.png"

        image = Image.new(
            "RGB",
            (640, 360),
            (40 * index, 80, 120),
        )

        draw = ImageDraw.Draw(image)

        draw.rectangle(
            (50, 60, 350, 280),
            fill=(220, 180, 90),
        )

        draw.text(
            (40, 310),
            f"CLI INTEGRATION {index}",
            fill=(255, 255, 255),
        )

        image.save(assets / filename)

        shots.append(
            {
                "shot_id": f"shot-{index:03d}",
                "image_path": f"assets/{filename}",
                "audio_path": None,
                "duration_frames": 24,
                "camera_motion": motion,
            }
        )

    storyboard = root / "storyboard.json"

    storyboard.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "storyboard_id": "real-cli",
                "title": "Real CLI Integration",
                "shots": shots,
            }
        ),
        encoding="utf-8",
    )

    return {
        "root": root,
        "storyboard": storyboard,
        "output": output,
        "cache": root / ".cache",
        "runner": CliRunner(),
    }


def invoke(project, args):
    result = project["runner"].invoke(
        app,
        args,
        terminal_width=120,
    )

    print("\nCOMMAND:", " ".join(args))
    print(result.output)
    print("EXIT CODE:", result.exit_code)

    if result.exception is not None:
        print(
            "EXCEPTION:",
            repr(result.exception),
        )

    return result


def render(project, filename, *flags):
    return invoke(
        project,
        [
            "render",
            str(project["storyboard"]),
            "--project-root",
            str(project["root"]),
            "--output",
            filename,
            *flags,
        ],
    )


def verify_output(project, filename):
    path = project["output"] / filename

    assert path.is_file()

    inspection = build_inspection_dependencies()

    metadata = inspection.probe.inspect(
        path,
        count_frames=True,
    )

    assert metadata.stream_count == 2
    assert metadata.duration_seconds == 3

    video = metadata.video_streams[0]
    audio = metadata.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.average_frame_rate == 24
    assert video.counted_frame_count == 72
    assert video.pixel_format == "yuv420p"

    assert audio.codec_name == "aac"
    assert audio.sample_rate == 48000
    assert audio.channels == 2

    inspection.decoder.validate(path)

    return path


def test_real_cli_validation(project):
    with patch(
        "ai_film_studio.bootstrap.FFmpegDiscovery.discover",
        side_effect=AssertionError("Validation must not discover executables."),
    ):
        result = invoke(
            project,
            [
                "validate",
                str(project["storyboard"]),
                "--project-root",
                str(project["root"]),
            ],
        )

    assert result.exit_code == 0
    assert "VALIDATION PASSED" in result.output
    assert "Real CLI Integration" in result.output
    assert not project["cache"].exists()


def test_real_cli_render_inspect_and_cache(project):
    cold = render(
        project,
        "cold.mp4",
    )

    assert cold.exit_code == 0, (
        cold.output,
        cold.exception,
    )

    assert "RENDER COMPLETED" in cold.output
    assert cold.output.count("RENDERED |") == 3
    assert cold.output.count("CACHE HIT |") == 0

    cold_path = verify_output(project, "cold.mp4")

    initial_hash = hash_file(cold_path)

    jobs = project["cache"] / "jobs"

    manifests = list(jobs.glob("*/manifest.json"))

    assert len(manifests) == 1

    first_manifest = manifests[0]
    first_manifest_bytes = first_manifest.read_bytes()

    warm = render(
        project,
        "warm.mp4",
    )

    assert warm.exit_code == 0, (
        warm.output,
        warm.exception,
    )

    assert "RENDER COMPLETED" in warm.output
    assert warm.output.count("CACHE HIT |") == 3
    assert warm.output.count("RENDERED |") == 0

    verify_output(project, "warm.mp4")

    assert first_manifest.read_bytes() == (first_manifest_bytes)

    assert hash_file(cold_path) == initial_hash

    no_cache = render(
        project,
        "no-cache.mp4",
        "--no-cache",
    )

    assert no_cache.exit_code == 0, (
        no_cache.output,
        no_cache.exception,
    )

    assert no_cache.output.count("RENDERED |") == 3
    assert no_cache.output.count("CACHE HIT |") == 0

    verify_output(project, "no-cache.mp4")

    assert len(list(jobs.glob("*/manifest.json"))) == 3

    for manifest in jobs.glob("*/manifest.json"):
        data = json.loads(manifest.read_text(encoding="utf-8"))

        assert data["status"] == "completed"

        assert len(data["completed_shots"]) == 3

        assert not (manifest.parent / "workspace").exists()

    protected = render(
        project,
        "cold.mp4",
    )

    assert protected.exit_code != 0

    assert isinstance(
        protected.exception,
        OutputExistsError,
    )

    assert hash_file(cold_path) == initial_hash

    assert len(list(jobs.glob("*/manifest.json"))) == 3

    overwritten = render(
        project,
        "cold.mp4",
        "--overwrite",
    )

    assert overwritten.exit_code == 0, (
        overwritten.output,
        overwritten.exception,
    )

    assert overwritten.output.count("CACHE HIT |") == 3

    verify_output(project, "cold.mp4")

    assert len(list(jobs.glob("*/manifest.json"))) == 4

    assert first_manifest.read_bytes() == (first_manifest_bytes)

    inspected = invoke(
        project,
        [
            "inspect",
            str(cold_path),
        ],
    )

    assert inspected.exit_code == 0

    assert "Media Information" in inspected.output
    assert "h264" in inspected.output
    assert "aac" in inspected.output
    assert "1920" in inspected.output
    assert "1080" in inspected.output
    assert "48000" in inspected.output
    assert "72" in inspected.output
