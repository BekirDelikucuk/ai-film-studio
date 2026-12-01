"""Permanent acceptance tests for the CLI runtime boundary."""

from unittest.mock import patch

import pytest
import typer

from ai_film_studio import main
from ai_film_studio.domain.errors import (
    DependencyError,
    OutputCommittedError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessTimeoutError,
    RenderError,
    StoryboardValidationError,
)
from ai_film_studio.interfaces import cli_runtime


@pytest.mark.parametrize(
    "result",
    [None, 0],
)
def test_successful_runtime_return(result, capsys):
    with patch.object(
        cli_runtime,
        "app",
        return_value=result,
    ) as application:
        code = cli_runtime.run_cli(["--help"])

    assert code == 0

    application.assert_called_once_with(
        args=["--help"],
        prog_name="ai-film-studio",
        standalone_mode=False,
    )

    captured = capsys.readouterr()

    assert captured.err == ""


def test_default_arguments_forwarded():
    with patch.object(
        cli_runtime,
        "app",
        return_value=None,
    ) as application:
        assert cli_runtime.run_cli() == 0

    application.assert_called_once_with(
        args=None,
        prog_name="ai-film-studio",
        standalone_mode=False,
    )


def test_tuple_arguments_forwarded():
    with patch.object(
        cli_runtime,
        "app",
        return_value=None,
    ) as application:
        assert cli_runtime.run_cli(("inspect", "film.mp4")) == 0

    assert application.call_args.kwargs["args"] == [
        "inspect",
        "film.mp4",
    ]


@pytest.mark.parametrize(
    "exit_code",
    [0, 1, 2, 3, 4, 5, 6, 130],
)
def test_integer_return_preserved(exit_code):
    with patch.object(
        cli_runtime,
        "app",
        return_value=exit_code,
    ):
        assert cli_runtime.run_cli([]) == exit_code


@pytest.mark.parametrize(
    "exit_code",
    [0, 2, 130],
)
def test_typer_exit_preserved(exit_code):
    with patch.object(
        cli_runtime,
        "app",
        side_effect=typer.Exit(exit_code),
    ):
        assert cli_runtime.run_cli([]) == exit_code


@pytest.mark.parametrize(
    ("error_type", "code", "label"),
    [
        (RenderError, 1, "OPERATION_FAILED"),
        (StoryboardValidationError, 2, "INVALID_INPUT"),
        (DependencyError, 3, "DEPENDENCY_ERROR"),
        (OutputExistsError, 4, "OUTPUT_EXISTS"),
        (ProcessTimeoutError, 5, "TIMEOUT"),
        (ProcessCancelledError, 130, "CANCELLED"),
        (KeyboardInterrupt, 130, "CANCELLED"),
        (typer.Abort, 130, "CANCELLED"),
        (RuntimeError, 1, "INTERNAL_ERROR"),
    ],
)
def test_runtime_exception_mapping(error_type, code, label, capsys):
    error = error_type() if error_type is typer.Abort else error_type("Synthetic failure.")

    with patch.object(
        cli_runtime,
        "app",
        side_effect=error,
    ):
        result = cli_runtime.run_cli([])

    assert result == code

    captured = capsys.readouterr()

    assert f"ERROR [{label}]" in captured.err
    assert captured.out == ""
    assert "Traceback" not in captured.err


def test_committed_output_runtime_warning(capsys):
    error = OutputCommittedError(
        job_id="job-committed",
        output_path="output/film.mp4",
        persistence_error=OSError("Synthetic manifest failure."),
    )

    with patch.object(
        cli_runtime,
        "app",
        side_effect=error,
    ):
        assert cli_runtime.run_cli([]) == 6

    captured = capsys.readouterr()

    assert "OUTPUT_COMMITTED" in captured.err
    assert "published" in captured.err
    assert "job-committed" in captured.err
    assert "output/film.mp4" in captured.err
    assert captured.out == ""


def test_runtime_terminal_safe_error(capsys):
    with patch.object(
        cli_runtime,
        "app",
        side_effect=RenderError("[bold red]Failure[/bold red]\x1b[2J\x07"),
    ):
        assert cli_runtime.run_cli([]) == 1

    captured = capsys.readouterr()

    assert "\x1b" not in captured.err
    assert "\x07" not in captured.err
    assert "\\x1b[2J" in captured.err
    assert "\\x07" in captured.err
    assert "[bold red]" in captured.err


def test_runtime_unexpected_details_hidden(capsys):
    with patch.object(
        cli_runtime,
        "app",
        side_effect=RuntimeError("private-marker-12345"),
    ):
        assert cli_runtime.run_cli([]) == 1

    captured = capsys.readouterr()

    assert "INTERNAL_ERROR" in captured.err
    assert "private-marker-12345" not in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize(
    "args",
    [
        ["unknown-command"],
        ["validate"],
        ["inspect"],
        ["validate", "storyboard.json"],
        [
            "render",
            "storyboard.json",
            "--project-root",
            ".",
        ],
    ],
)
def test_real_typer_usage_errors(args, capsys):
    assert cli_runtime.run_cli(args) == 2

    captured = capsys.readouterr()

    assert "INVALID_ARGUMENTS" in captured.err
    assert "--help" in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize(
    "args",
    [
        ["--help"],
        ["validate", "--help"],
        ["render", "--help"],
        ["inspect", "--help"],
    ],
)
def test_real_help_commands(args, capsys):
    assert cli_runtime.run_cli(args) == 0

    captured = capsys.readouterr()

    assert "Usage" in captured.out
    assert captured.err == ""


def test_no_arguments_help(capsys):
    assert cli_runtime.run_cli([]) == 2

    captured = capsys.readouterr()

    assert "Usage" in captured.out
    assert captured.err == ""


def test_package_main_delegation():
    with patch.object(
        cli_runtime,
        "run_cli",
        return_value=6,
    ) as runtime:
        assert main() == 6

    runtime.assert_called_once_with()
