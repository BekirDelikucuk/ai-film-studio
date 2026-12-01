"""Real subprocess acceptance for both public CLI entry points."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.bootstrap import (
    build_inspection_dependencies,
)
from ai_film_studio.infrastructure.cache_keys import hash_file


def invoke(command, args, *, cwd=None, env=None):
    result = subprocess.run(
        [*command, *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )

    print("\nCOMMAND:", [*command, *args])
    print("STDOUT:", result.stdout)
    print("STDERR:", result.stderr)
    print("EXIT CODE:", result.returncode)

    assert "Traceback (most recent call last)" not in result.stderr

    return result


@pytest.fixture
def module_command():
    return [
        sys.executable,
        "-m",
        "ai_film_studio",
    ]


@pytest.fixture
def installed_command():
    name = "ai-film-studio.exe" if os.name == "nt" else "ai-film-studio"

    executable = Path(sys.executable).parent / name

    assert executable.is_file(), executable

    return [str(executable)]


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()

    assets = root / "assets"
    assets.mkdir()

    output = root / "output"
    output.mkdir()

    shots = []

    for index, motion in enumerate(
        ("static", "zoom_in"),
        start=1,
    ):
        filename = f"shot-{index:03d}.png"

        image = Image.new(
            "RGB",
            (640, 360),
            (50 * index, 90, 140),
        )

        draw = ImageDraw.Draw(image)

        draw.rectangle(
            (80, 70, 400, 290),
            fill=(220, 180, 90),
        )

        draw.text(
            (40, 320),
            f"SUBPROCESS TEST {index}",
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
                "storyboard_id": "subprocess-test",
                "title": "Subprocess Acceptance",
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
    }


@pytest.mark.parametrize(
    "fixture_name",
    ["module_command", "installed_command"],
)
def test_entry_point_help(fixture_name, request):
    command = request.getfixturevalue(fixture_name)

    result = invoke(command, ["--help"])

    assert result.returncode == 0
    assert "Usage" in result.stdout

    for name in (
        "validate",
        "render",
        "inspect",
    ):
        assert name in result.stdout


@pytest.mark.parametrize(
    "fixture_name",
    ["module_command", "installed_command"],
)
def test_entry_point_invalid_command(fixture_name, request):
    command = request.getfixturevalue(fixture_name)

    result = invoke(
        command,
        ["unknown-command"],
    )

    assert result.returncode == 2
    assert "INVALID_ARGUMENTS" in result.stderr
    assert "INVALID_ARGUMENTS" not in result.stdout


def test_import_has_no_project_side_effects(
    tmp_path,
):
    root = tmp_path.resolve()

    before = set(root.iterdir())

    result = invoke(
        [sys.executable],
        [
            "-c",
            (
                "import ai_film_studio; "
                "import ai_film_studio.__main__; "
                "import ai_film_studio.interfaces.cli_runtime; "
                "print('IMPORT PASSED')"
            ),
        ],
        cwd=root,
    )

    assert result.returncode == 0
    assert "IMPORT PASSED" in result.stdout

    assert set(root.iterdir()) == before


def test_missing_dependency(project, module_command):
    env = os.environ.copy()

    env["PATH"] = str(project["root"] / "nonexistent-bin")

    result = invoke(
        module_command,
        [
            "inspect",
            str(project["output"] / "missing.mp4"),
        ],
        env=env,
    )

    assert result.returncode == 3
    assert "DEPENDENCY_ERROR" in result.stderr

    assert not project["cache"].exists()


def test_invalid_storyboard(project, module_command):
    project["storyboard"].write_text(
        "{invalid-json",
        encoding="utf-8",
    )

    result = invoke(
        module_command,
        [
            "validate",
            str(project["storyboard"]),
            "--project-root",
            str(project["root"]),
        ],
    )

    assert result.returncode == 2
    assert "INVALID_INPUT" in result.stderr
    assert "VALIDATION PASSED" not in result.stdout
    assert not project["cache"].exists()


def test_real_subprocess_production(
    project,
    module_command,
    installed_command,
):
    root = project["root"]

    common = [
        str(project["storyboard"]),
        "--project-root",
        str(root),
    ]

    validated = invoke(
        module_command,
        ["validate", *common],
    )

    assert validated.returncode == 0
    assert "VALIDATION PASSED" in validated.stdout
    assert not project["cache"].exists()

    rendered = invoke(
        installed_command,
        [
            "render",
            *common,
            "--output",
            "film.mp4",
        ],
    )

    assert rendered.returncode == 0
    assert "RENDER COMPLETED" in rendered.stdout
    assert rendered.stdout.count("RENDERED |") == 2

    film = project["output"] / "film.mp4"

    assert film.is_file()

    before_hash = hash_file(film)

    inspection = build_inspection_dependencies()

    metadata = inspection.probe.inspect(
        film,
        count_frames=True,
    )

    assert metadata.stream_count == 2
    assert metadata.duration_seconds == 2

    video = metadata.video_streams[0]
    audio = metadata.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.average_frame_rate == 24
    assert video.counted_frame_count == 48
    assert video.pixel_format == "yuv420p"

    assert audio.codec_name == "aac"
    assert audio.sample_rate == 48000
    assert audio.channels == 2

    inspection.decoder.validate(film)

    inspected = invoke(
        module_command,
        ["inspect", str(film)],
    )

    assert inspected.returncode == 0

    for marker in (
        "Media Information",
        "h264",
        "aac",
        "1920",
        "1080",
        "48000",
    ):
        assert marker in inspected.stdout

    jobs = project["cache"] / "jobs"

    first_manifests = list(jobs.glob("*/manifest.json"))

    assert len(first_manifests) == 1

    protected = invoke(
        module_command,
        [
            "render",
            *common,
            "--output",
            "film.mp4",
        ],
    )

    assert protected.returncode == 4
    assert "OUTPUT_EXISTS" in protected.stderr
    assert "--overwrite" in protected.stderr
    assert "RENDER COMPLETED" not in protected.stdout
    assert hash_file(film) == before_hash

    assert list(jobs.glob("*/manifest.json")) == first_manifests

    unsafe = invoke(
        installed_command,
        [
            "render",
            *common,
            "--output",
            "../escape.mp4",
        ],
    )

    assert unsafe.returncode == 2
    assert "INVALID_INPUT" in unsafe.stderr

    assert not (root / "escape.mp4").exists()
    assert hash_file(film) == before_hash

    assert len(list(jobs.glob("*/manifest.json"))) == 1

    data = json.loads(first_manifests[0].read_text(encoding="utf-8"))

    assert data["status"] == "completed"

    assert not (first_manifests[0].parent / "workspace").exists()
