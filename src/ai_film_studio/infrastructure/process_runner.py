"""Safe local subprocess execution for media tools."""

import math
import os
import subprocess
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event

from ai_film_studio.domain.errors import (
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)

DEFAULT_TIMEOUT_SECONDS = 120.0
POLL_INTERVAL_SECONDS = 0.1
MAX_ERROR_TEXT = 4000
CLEANUP_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class ProcessResult:
    """Immutable result of a successful local process."""

    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    elapsed_seconds: float


class ProcessRunner:
    """Execute trusted local commands without a shell."""

    def run(
        self,
        executable: Path,
        arguments: Sequence[str] = (),
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        cancel_event: Event | None = None,
    ) -> ProcessResult:
        """Execute a local process and capture its output."""
        self._validate_executable(executable)
        self._validate_timeout(timeout)

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Process cancelled before execution.")

        command = (str(executable), *arguments)
        started_at = time.monotonic()
        deadline = started_at + timeout

        try:
            process = subprocess.Popen(
                command,
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=False,
            )
        except (OSError, ValueError) as exc:
            raise ProcessExecutionError(f"Cannot start process: {executable}: {exc}") from exc

        try:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise ProcessCancelledError(f"Process cancelled: {executable.name}")

                remaining = deadline - time.monotonic()

                if remaining <= 0:
                    raise ProcessTimeoutError(
                        f"Process exceeded timeout of {timeout} seconds: {executable.name}"
                    )

                try:
                    stdout, stderr = process.communicate(
                        timeout=min(
                            remaining,
                            POLL_INTERVAL_SECONDS,
                        )
                    )
                    break

                except subprocess.TimeoutExpired:
                    continue

        except KeyboardInterrupt as exc:
            self._cleanup(process)

            raise ProcessCancelledError(f"Process interrupted: {executable.name}") from exc

        except (ProcessCancelledError, ProcessTimeoutError):
            self._cleanup(process)
            raise

        except OSError as exc:
            self._cleanup(process)

            raise ProcessExecutionError(f"Process communication failed: {executable.name}") from exc

        decoded_stdout = stdout.decode(
            "utf-8",
            errors="replace",
        )
        decoded_stderr = stderr.decode(
            "utf-8",
            errors="replace",
        )

        returncode = process.returncode
        elapsed_seconds = time.monotonic() - started_at

        if returncode != 0:
            diagnostic = (decoded_stderr or decoded_stdout)[-MAX_ERROR_TEXT:]

            raise ProcessExecutionError(
                f"{executable.name} failed with exit code {returncode}: {diagnostic}"
            )

        return ProcessResult(
            command=command,
            returncode=returncode,
            stdout=decoded_stdout,
            stderr=decoded_stderr,
            elapsed_seconds=elapsed_seconds,
        )

    def _validate_executable(
        self,
        executable: Path,
    ) -> None:
        """Require an absolute local executable path."""
        if not executable.is_absolute():
            raise ProcessExecutionError("Executable path must be absolute.")

        if executable.drive.startswith("\\\\"):
            raise ProcessExecutionError("Network and device paths are unsupported.")

        if os.name == "nt" and executable.suffix.lower() != ".exe":
            raise ProcessExecutionError("Windows executable must be an .exe file.")

    def _validate_timeout(self, timeout: float) -> None:
        """Require a finite positive execution timeout."""
        if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ProcessExecutionError("Timeout must be finite and positive.")

    def _cleanup(
        self,
        process: subprocess.Popen[bytes],
    ) -> None:
        """Terminate and reap a direct child process."""
        try:
            if process.poll() is None:
                process.kill()

            process.wait(timeout=CLEANUP_TIMEOUT_SECONDS)

            process.communicate(timeout=CLEANUP_TIMEOUT_SECONDS)

        except subprocess.TimeoutExpired as exc:
            raise ProcessExecutionError("Child process cleanup timed out.") from exc

        except OSError as exc:
            raise ProcessExecutionError("Failed to clean up child process.") from exc
