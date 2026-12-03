from typer.testing import CliRunner

from ai_film_studio.interfaces.cli import app
from ai_film_studio.interfaces.cli_runtime import run_cli


def test_module_entry_reports_image_failure_as_nonzero(tmp_path):
    assert run_cli(["image", "inspect", "missing", "--project-root", str(tmp_path)]) == 1


def test_image_help_lists_commands():
    result = CliRunner().invoke(app, ["image", "--help"])
    assert result.exit_code == 0
    for command in (
        "generate",
        "resume",
        "regenerate-shot",
        "inspect",
        "approve",
        "export-bindings",
        "recover-resources",
    ):
        assert command in result.output


def test_review_cli_rejects_invalid_arguments_without_runtime(tmp_path, monkeypatch):
    from ai_film_studio.image_provider.interfaces import cli

    def fail_runtime(*args):
        raise AssertionError("Review must not construct a runtime")

    monkeypatch.setattr(cli, "_runtime", fail_runtime)
    runner = CliRunner()
    for command, code in (
        (["inspect", "../bad"], 1),
        (["approve", "candidate-test", "--expected-image-sha256", "bad"], 1),
        (
            [
                "export-bindings",
                "rev-" + "a" * 32,
                "--expected-content-sha256",
                "a" * 64,
                "--selection",
                "../bad",
            ],
            2,
        ),
    ):
        result = runner.invoke(app, ["image", *command, "--project-root", str(tmp_path)])
        assert result.exit_code == code, result.output
