"""Permanent tests for the public CLI error contract."""

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.errors import (
    AssetValidationError,
    CacheError,
    DependencyError,
    FilmStudioError,
    ManifestError,
    MediaValidationError,
    OutputCommittedError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RecoveryError,
    RenderError,
    StoryboardValidationError,
    UnsafePathError,
)
from ai_film_studio.domain.models import Storyboard
from ai_film_studio.interfaces.cli_errors import (
    ExitCode,
    classify_error,
    safe_error_text,
)


@pytest.mark.parametrize(
    ("error_type", "code", "label"),
    [
        (FilmStudioError, 1, "OPERATION_FAILED"),
        (RenderError, 1, "OPERATION_FAILED"),
        (CacheError, 1, "OPERATION_FAILED"),
        (ManifestError, 1, "OPERATION_FAILED"),
        (MediaValidationError, 1, "OPERATION_FAILED"),
        (RecoveryError, 1, "OPERATION_FAILED"),
        (ProcessExecutionError, 1, "OPERATION_FAILED"),
        (StoryboardValidationError, 2, "INVALID_INPUT"),
        (AssetValidationError, 2, "INVALID_INPUT"),
        (UnsafePathError, 2, "INVALID_INPUT"),
        (DependencyError, 3, "DEPENDENCY_ERROR"),
        (OutputExistsError, 4, "OUTPUT_EXISTS"),
        (ProcessTimeoutError, 5, "TIMEOUT"),
        (ProcessCancelledError, 130, "CANCELLED"),
        (KeyboardInterrupt, 130, "CANCELLED"),
        (RuntimeError, 1, "INTERNAL_ERROR"),
        (ValueError, 1, "INTERNAL_ERROR"),
        (OSError, 1, "INTERNAL_ERROR"),
    ],
)
def test_exception_classification(error_type, code, label):
    result = classify_error(error_type("Synthetic test error."))

    assert int(result.code) == code
    assert result.label == label
    assert result.message
    assert result.hint


def test_public_exit_code_values():
    assert {item.name: int(item) for item in ExitCode} == {
        "SUCCESS": 0,
        "FAILURE": 1,
        "INVALID_INPUT": 2,
        "DEPENDENCY_ERROR": 3,
        "OUTPUT_EXISTS": 4,
        "TIMEOUT": 5,
        "OUTPUT_COMMITTED": 6,
        "CANCELLED": 130,
    }


def test_pydantic_validation_error():
    with pytest.raises(ValidationError) as captured:
        Storyboard.model_validate({})

    result = classify_error(captured.value)

    assert result.code == ExitCode.INVALID_INPUT


def test_output_exists_hint():
    result = classify_error(OutputExistsError("Existing film.mp4"))

    assert result.code == ExitCode.OUTPUT_EXISTS
    assert "film.mp4" in result.message
    assert "--overwrite" in result.hint
    assert "intentional" in result.hint


def test_committed_output_has_distinct_status():
    result = classify_error(
        OutputCommittedError(
            job_id="job-test",
            output_path="output/film.mp4",
            persistence_error=OSError("Private persistence detail."),
        )
    )

    assert result.code == ExitCode.OUTPUT_COMMITTED
    assert result.label == "OUTPUT_COMMITTED"
    assert "published" in result.message
    assert "job-test" in result.message
    assert "output/film.mp4" in result.message
    assert "Inspect" in result.hint
    assert "Private persistence detail" not in result.message


def test_committed_output_details_are_sanitized():
    result = classify_error(
        OutputCommittedError(
            job_id="job-test\x1b[2J",
            output_path="film.mp4\x07",
            persistence_error=OSError("test"),
        )
    )

    assert "\x1b" not in result.message
    assert "\x07" not in result.message
    assert "\\x1b" in result.message
    assert "\\x07" in result.message


@pytest.mark.parametrize(
    "error_type",
    [RuntimeError, ValueError, OSError],
)
def test_unexpected_exception_details_hidden(error_type):
    secret = "private-internal-error-marker"

    result = classify_error(error_type(secret))

    assert result.code == ExitCode.FAILURE
    assert result.label == "INTERNAL_ERROR"
    assert secret not in result.message
    assert secret not in result.hint


@pytest.mark.parametrize(
    "error_type",
    [
        StoryboardValidationError,
        AssetValidationError,
        UnsafePathError,
        RenderError,
        DependencyError,
        OutputExistsError,
        ProcessTimeoutError,
    ],
)
def test_expected_error_details_sanitized(error_type):
    result = classify_error(error_type("Invalid\x1b[2J\x07\ninput"))

    assert all(char.isprintable() for char in result.message)

    assert "\\x1b[2J" in result.message
    assert "\\x07" in result.message
    assert "\\n" in result.message


@pytest.mark.parametrize(
    "value",
    [
        "\x00",
        "\x07",
        "\x1b",
        "\r",
        "\n",
        "\t",
        "\x7f",
        "\x9b",
        "\u202e",
        "\u2066",
    ],
)
def test_control_characters_escaped(value):
    result = safe_error_text(value)

    assert result != value
    assert result.isprintable()


@pytest.mark.parametrize(
    "value",
    [
        "Normal error message.",
        "Turkish: \u0130stanbul \u00e7 \u015f",
        "[bold red]Literal text[/bold red]",
        "C:\\Local Projects\\film.mp4",
    ],
)
def test_printable_error_text_preserved(value):
    assert safe_error_text(value) == value


def test_long_error_message_truncated():
    result = safe_error_text("x" * 10000)

    assert len(result) < 4100
    assert result.endswith("[truncated]")


def test_exact_message_limit_preserved():
    value = "x" * 4000

    assert safe_error_text(value) == value


def test_nonstring_error_text():
    assert safe_error_text(123) == "123"
    assert safe_error_text(None) == "None"
