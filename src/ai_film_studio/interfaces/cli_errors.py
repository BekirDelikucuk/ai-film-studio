"""Stable error classification for the production CLI."""

from dataclasses import dataclass
from enum import IntEnum

from pydantic import ValidationError

from ai_film_studio.domain.errors import (
    AssetValidationError,
    DependencyError,
    FilmStudioError,
    OutputCommittedError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessTimeoutError,
    StoryboardValidationError,
    UnsafePathError,
)


class ExitCode(IntEnum):
    """Public CLI process exit codes."""

    SUCCESS = 0
    FAILURE = 1
    INVALID_INPUT = 2
    DEPENDENCY_ERROR = 3
    OUTPUT_EXISTS = 4
    TIMEOUT = 5
    OUTPUT_COMMITTED = 6
    CANCELLED = 130


@dataclass(frozen=True, slots=True)
class CLIError:
    """Safe presentation data for a classified failure."""

    code: ExitCode
    label: str
    message: str
    hint: str | None = None


def safe_error_text(value: object) -> str:
    """Bound and escape externally derived terminal text."""

    text = str(value)

    if len(text) > 4000:
        text = text[:4000] + " ... [truncated]"

    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in text)


def classify_error(error: BaseException) -> CLIError:
    """Map specific failures before their parent classes."""

    if isinstance(error, OutputCommittedError):
        return CLIError(
            code=ExitCode.OUTPUT_COMMITTED,
            label="OUTPUT_COMMITTED",
            message=(
                "The verified output was published, "
                "but job completion persistence failed. "
                f"Job: {safe_error_text(error.job_id)}. "
                f"Output: {safe_error_text(error.output_path)}."
            ),
            hint=("Inspect the existing output and job record before retrying."),
        )

    if isinstance(
        error,
        (ProcessCancelledError, KeyboardInterrupt),
    ):
        return CLIError(
            code=ExitCode.CANCELLED,
            label="CANCELLED",
            message="Operation cancelled by the operator.",
            hint=(
                "Check existing output and job state before retrying. "
                "Verified cached artifacts may remain reusable."
            ),
        )

    if isinstance(error, ProcessTimeoutError):
        return CLIError(
            code=ExitCode.TIMEOUT,
            label="TIMEOUT",
            message=safe_error_text(error),
            hint="Check local resources and operation timeout settings.",
        )

    if isinstance(error, OutputExistsError):
        return CLIError(
            code=ExitCode.OUTPUT_EXISTS,
            label="OUTPUT_EXISTS",
            message=safe_error_text(error),
            hint=(
                "Choose a different output name or use --overwrite "
                "only if replacement is intentional."
            ),
        )

    if isinstance(error, DependencyError):
        return CLIError(
            code=ExitCode.DEPENDENCY_ERROR,
            label="DEPENDENCY_ERROR",
            message=safe_error_text(error),
            hint="Check local FFmpeg and FFprobe configuration.",
        )

    if isinstance(
        error,
        (
            StoryboardValidationError,
            AssetValidationError,
            UnsafePathError,
            ValidationError,
        ),
    ):
        return CLIError(
            code=ExitCode.INVALID_INPUT,
            label="INVALID_INPUT",
            message=safe_error_text(error),
            hint="Check the supplied configuration and local input files.",
        )

    if isinstance(error, FilmStudioError):
        return CLIError(
            code=ExitCode.FAILURE,
            label="OPERATION_FAILED",
            message=safe_error_text(error),
            hint="Check the local project and available job records.",
        )

    return CLIError(
        code=ExitCode.FAILURE,
        label="INTERNAL_ERROR",
        message="An unexpected internal error occurred.",
        hint="Check the operation and local job records before retrying.",
    )
