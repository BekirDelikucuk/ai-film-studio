"""Security regression tests for the local CLI boundary."""

import json
from io import StringIO
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from typer.testing import CliRunner

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import UnsafePathError
from ai_film_studio.domain.progress import (
    ProgressKind,
    RenderProgress,
)
from ai_film_studio.infrastructure.storyboard_loader import (
    LocalStoryboardLoader,
)
from ai_film_studio.interfaces import cli


@pytest.mark.parametrize(
    "filename",
    [
        "CON.json",
        "NUL.json",
        "PRN.json",
        "AUX.json",
        "COM1.json",
        "LPT1.json",
        "file:stream.json",
        "bad?.json",
        "bad*.json",
        "bad<name.json",
        "bad>name.json",
        "bad|name.json",
        'bad"name.json',
        "bad\x00name.json",
        "bad\x1bname.json",
    ],
)
def test_unsafe_storyboard_filename_rejected(tmp_path, filename):
    candidate = tmp_path.resolve() / filename

    with pytest.raises(UnsafePathError):
        LocalStoryboardLoader().load(candidate)


@pytest.mark.parametrize(
    "component",
    [
        "CON",
        "NUL",
        "COM1",
        "trailing.",
        "trailing ",
        "bad:name",
        "bad?name",
    ],
)
def test_unsafe_storyboard_parent_rejected(tmp_path, component):
    candidate = tmp_path.resolve() / component / "storyboard.json"

    with pytest.raises(UnsafePathError):
        LocalStoryboardLoader().load(candidate)


@pytest.mark.parametrize(
    "value",
    [
        "\x1b[2J",
        "\x1b[31m",
        "\x07",
        "\x00",
        "\r",
        "\n",
        "\t",
        "\x7f",
        "\x9b",
        "\u202e",
        "\u2066",
    ],
)
def test_nonprintable_text_is_escaped(value):
    result = cli._safe_terminal_text(value)

    assert result != value

    assert all(char.isprintable() for char in result)


@pytest.mark.parametrize(
    "value",
    [
        "The Last Signal",
        "Turkish: \u0130stanbul \u00e7 \u015f",
        "[bold red]Literal text[/bold red]",
        "C:\\Local Projects\\Film",
    ],
)
def test_printable_text_is_preserved(value):
    assert cli._safe_terminal_text(value) == value


def test_control_characters_in_storyboard_title(
    tmp_path,
):
    root = tmp_path.resolve()

    document = {
        "schema_version": "1.0",
        "storyboard_id": "security-test",
        "title": "Film\x1b[2J\x07",
        "shots": [
            {
                "shot_id": "shot-001",
                "image_path": "assets/shot-001.png",
                "duration_frames": 24,
            }
        ],
    }

    path = root / "storyboard.json"

    path.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    with patch.object(
        cli,
        "build_validation_dependencies",
        return_value=Mock(),
    ):
        result = CliRunner().invoke(
            cli.app,
            [
                "validate",
                str(path),
                "--project-root",
                str(root),
            ],
        )

    assert result.exit_code == 0
    assert "\x1b[2J" not in result.output
    assert "\x07" not in result.output
    assert "\\x1b[2J" in result.output
    assert "\\x07" in result.output


def test_warning_progress_is_terminal_safe():
    buffer = StringIO()

    console = Console(
        file=buffer,
        force_terminal=False,
        width=120,
    )

    progress = RenderProgress(
        job_id="job-security",
        status=RenderStatus.RENDERING,
        kind=ProgressKind.WARNING,
        total_shots=1,
        total_frames=24,
        message="Warning\x1b[2J\x07",
    )

    cli._print_progress(
        console,
        progress,
    )

    result = buffer.getvalue()

    assert "\x1b[2J" not in result
    assert "\x07" not in result
    assert "\\x1b[2J" in result
    assert "\\x07" in result
    assert "WARNING" in result


def test_shot_identifier_is_terminal_safe():
    buffer = StringIO()

    console = Console(
        file=buffer,
        force_terminal=False,
        width=120,
    )

    progress = RenderProgress(
        job_id="job-security",
        status=RenderStatus.RENDERING,
        kind=ProgressKind.SHOT_RENDERED,
        total_shots=2,
        total_frames=48,
        completed_shots=1,
        completed_frames=24,
        rendered_shots=1,
        shot_id="shot-001\x1b[2J",
    )

    cli._print_progress(
        console,
        progress,
    )

    result = buffer.getvalue()

    assert "\x1b[2J" not in result
    assert "\\x1b[2J" in result
    assert "RENDERED" in result
    assert "50.0%" in result
