"""CLI parsing, delegation and presentation tests."""

import json
from decimal import Decimal
from fractions import Fraction
from unittest.mock import Mock, patch

import pytest
from typer.testing import CliRunner

from ai_film_studio.domain.errors import (
    RenderError,
    StoryboardValidationError,
)
from ai_film_studio.domain.media import (
    MediaMetadata,
    StreamMetadata,
)
from ai_film_studio.domain.models import Storyboard
from ai_film_studio.interfaces import cli


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()

    document = {
        "schema_version": "1.0",
        "storyboard_id": "cli-test",
        "title": "CLI Acceptance",
        "shots": [
            {
                "shot_id": "shot-001",
                "image_path": "assets/shot-001.png",
                "duration_frames": 24,
                "camera_motion": "static",
            }
        ],
    }

    path = root / "storyboard.json"

    path.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    return {
        "root": root,
        "path": path,
        "document": document,
        "storyboard": Storyboard.model_validate(document),
    }


def arguments(project, command):
    return [
        command,
        str(project["path"]),
        "--project-root",
        str(project["root"]),
    ]


@pytest.mark.parametrize(
    "command",
    [None, "validate", "render", "inspect"],
)
def test_help_succeeds(runner, command):
    args = ["--help"] if command is None else [command, "--help"]

    result = runner.invoke(cli.app, args)

    assert result.exit_code == 0
    assert "Usage" in result.output


@pytest.mark.parametrize(
    "args",
    [
        ["validate"],
        ["render"],
        ["inspect"],
        ["unknown-command"],
        ["validate", "storyboard.json"],
        [
            "render",
            "storyboard.json",
            "--project-root",
            ".",
        ],
    ],
)
def test_missing_or_invalid_arguments(runner, args):
    result = runner.invoke(cli.app, args)

    assert result.exit_code == 2


def test_validate_delegation(runner, project):
    dependencies = Mock()

    with (
        patch.object(
            cli,
            "build_validation_dependencies",
            return_value=dependencies,
        ) as factory,
        patch.object(
            cli,
            "build_render_dependencies",
            side_effect=AssertionError("Unexpected render factory."),
        ),
        patch.object(
            cli,
            "build_inspection_dependencies",
            side_effect=AssertionError("Unexpected inspection factory."),
        ),
    ):
        result = runner.invoke(
            cli.app,
            arguments(project, "validate"),
        )

    assert result.exit_code == 0, result.output

    factory.assert_called_once()

    settings = factory.call_args.args[0]

    assert settings.project_root == project["root"]

    dependencies.storyboard_validator.validate.assert_called_once_with(project["storyboard"])

    assert "VALIDATION PASSED" in result.output
    assert "CLI Acceptance" in result.output
    assert "24" in result.output
    assert "1.000 seconds" in result.output


def test_invalid_storyboard_prevents_factory(runner, project):
    project["path"].write_text(
        "{invalid",
        encoding="utf-8",
    )

    with patch.object(
        cli,
        "build_validation_dependencies",
    ) as factory:
        result = runner.invoke(
            cli.app,
            arguments(project, "validate"),
        )

    assert result.exit_code != 0

    assert isinstance(
        result.exception,
        StoryboardValidationError,
    )

    factory.assert_not_called()

    assert "VALIDATION PASSED" not in result.output


def test_validation_failure_does_not_report_success(runner, project):
    dependencies = Mock()

    error = StoryboardValidationError("Synthetic invalid asset.")

    dependencies.storyboard_validator.validate.side_effect = error

    with patch.object(
        cli,
        "build_validation_dependencies",
        return_value=dependencies,
    ):
        result = runner.invoke(
            cli.app,
            arguments(project, "validate"),
        )

    assert result.exception is error
    assert result.exit_code != 0
    assert "VALIDATION PASSED" not in result.output


@pytest.mark.parametrize(
    ("flags", "overwrite", "use_cache"),
    [
        ([], False, True),
        (["--overwrite"], True, True),
        (["--no-cache"], False, False),
        (
            ["--overwrite", "--no-cache"],
            True,
            False,
        ),
    ],
)
def test_render_flags_forwarded(
    runner,
    project,
    flags,
    overwrite,
    use_cache,
):
    dependencies = Mock()

    response = Mock(
        output_path="output/film.mp4",
        total_shots=1,
        total_frames=24,
        media_duration_seconds=1.0,
        cache_hits=0,
        rendered_shots=1,
        elapsed_seconds=0.5,
    )

    response.job.job_id = "job-cli-test"

    dependencies.render_service.render.return_value = response

    with patch.object(
        cli,
        "build_render_dependencies",
        return_value=dependencies,
    ) as factory:
        result = runner.invoke(
            cli.app,
            arguments(project, "render") + ["--output", "film.mp4"] + flags,
        )

    assert result.exit_code == 0, (
        result.output,
        result.exception,
    )

    factory.assert_called_once()

    dependencies.render_service.render.assert_called_once()

    call = dependencies.render_service.render.call_args

    request = call.args[0]

    assert request.storyboard == project["storyboard"]
    assert request.output_path == "film.mp4"
    assert request.overwrite is overwrite
    assert request.use_cache is use_cache

    assert request.profile == (factory.call_args.args[0].profile)

    assert callable(call.kwargs["observer"])

    assert "RENDER COMPLETED" in result.output
    assert "job-cli-test" in result.output


def test_render_failure_does_not_report_success(runner, project):
    dependencies = Mock()

    error = RenderError("Synthetic rendering failure.")

    dependencies.render_service.render.side_effect = error

    with patch.object(
        cli,
        "build_render_dependencies",
        return_value=dependencies,
    ):
        result = runner.invoke(
            cli.app,
            arguments(project, "render") + ["--output", "film.mp4"],
        )

    assert result.exit_code != 0
    assert result.exception is error
    assert "RENDER COMPLETED" not in result.output


def test_output_path_forwarded_without_rewriting(runner, project):
    dependencies = Mock()

    error = RenderError("Synthetic output rejection.")

    dependencies.render_service.render.side_effect = error

    with patch.object(
        cli,
        "build_render_dependencies",
        return_value=dependencies,
    ):
        result = runner.invoke(
            cli.app,
            arguments(project, "render") + ["--output", "../escape.mp4"],
        )

    assert result.exit_code != 0

    request = dependencies.render_service.render.call_args.args[0]

    assert request.output_path == "../escape.mp4"


def test_inspect_delegation(runner, project):
    path = project["root"] / "film.mp4"

    metadata = MediaMetadata(
        path=path,
        format_names=("mov", "mp4"),
        duration_seconds=Decimal("1.0"),
        file_size_bytes=4096,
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
            StreamMetadata(
                index=1,
                codec_type="audio",
                codec_name="aac",
                sample_rate=48000,
                channels=2,
                channel_layout="stereo",
            ),
        ),
    )

    dependencies = Mock()

    dependencies.probe.inspect.return_value = metadata

    with (
        patch.object(
            cli,
            "build_inspection_dependencies",
            return_value=dependencies,
        ) as factory,
        patch.object(
            cli,
            "build_render_dependencies",
            side_effect=AssertionError("Inspection must not render."),
        ),
    ):
        result = runner.invoke(
            cli.app,
            ["inspect", str(path)],
        )

    assert result.exit_code == 0, result.output

    factory.assert_called_once_with()

    dependencies.probe.inspect.assert_called_once_with(
        path,
        count_frames=True,
    )

    assert "Media Information" in result.output
    assert "h264" in result.output
    assert "aac" in result.output
    assert "1920" in result.output
    assert "1080" in result.output
    assert "48000" in result.output
    assert "Unknown" in result.output


def test_markup_in_storyboard_title_is_literal(runner, project):
    project["document"]["title"] = "[bold red]Literal title[/bold red]"

    project["path"].write_text(
        json.dumps(project["document"]),
        encoding="utf-8",
    )

    with patch.object(
        cli,
        "build_validation_dependencies",
        return_value=Mock(),
    ):
        result = runner.invoke(
            cli.app,
            arguments(project, "validate"),
            terminal_width=120,
        )

    assert result.exit_code == 0
    assert "[bold red]" in result.output
    assert "[/bold red]" in result.output


def test_relative_project_root(runner, project, monkeypatch):
    monkeypatch.chdir(project["root"])

    with patch.object(
        cli,
        "build_validation_dependencies",
        return_value=Mock(),
    ) as factory:
        result = runner.invoke(
            cli.app,
            [
                "validate",
                "storyboard.json",
                "--project-root",
                ".",
            ],
        )

    assert result.exit_code == 0

    settings = factory.call_args.args[0]

    assert settings.project_root == project["root"]
