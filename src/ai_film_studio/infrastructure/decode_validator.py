"""Strict local media decoding validation using FFmpeg."""

from pathlib import Path
from threading import Event

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessRunner,
)

DEFAULT_DECODE_TIMEOUT = 120.0

_SUPPORTED_EXTENSIONS = frozenset(
    {
        ".mp4",
        ".mkv",
        ".wav",
    }
)


class FFmpegDecodeValidator:
    """Verify full decoding of local media streams."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        *,
        timeout: float = DEFAULT_DECODE_TIMEOUT,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._timeout = timeout

    def validate(
        self,
        path: Path,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Decode video and audio without creating media files."""
        resolved = self._validate_path(path)

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-abort_on",
            "empty_output+empty_output_stream",
            "-err_detect",
            "explode",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,wav",
            "-i",
            str(resolved),
            "-map",
            "0:v?",
            "-map",
            "0:a?",
            "-f",
            "null",
            "-",
        ]

        try:
            result = self._runner.run(
                self._executable,
                arguments,
                timeout=self._timeout,
                cancel_event=cancel_event,
            )

        except (ProcessCancelledError, ProcessTimeoutError):
            raise

        except ProcessExecutionError as exc:
            raise MediaValidationError(f"Media decoding failed: {resolved}: {exc}") from exc

        if result.returncode != 0:
            raise MediaValidationError(
                f"Media decoding failed with exit code {result.returncode}: {resolved}"
            )

        if result.stderr.strip():
            raise MediaValidationError(
                f"FFmpeg reported decoding errors: {resolved}: {result.stderr[-4000:]}"
            )

    def _validate_path(self, path: Path) -> Path:
        """Require an existing absolute local media file."""
        if not path.is_absolute():
            raise MediaValidationError("Media path must be absolute.")

        if path.drive.startswith("\\\\"):
            raise MediaValidationError("Network and device media paths are unsupported.")

        try:
            resolved = path.resolve(strict=True)

            if resolved.drive.startswith("\\\\"):
                raise MediaValidationError("Resolved network media path is unsupported.")

            if not resolved.is_file():
                raise MediaValidationError(f"Media path is not a file: {resolved}")

        except (OSError, RuntimeError, ValueError) as exc:
            raise MediaValidationError(f"Invalid media path: {path}") from exc

        if resolved.suffix.lower() not in _SUPPORTED_EXTENSIONS:
            raise MediaValidationError(f"Unsupported media extension: {resolved}")

        return resolved
