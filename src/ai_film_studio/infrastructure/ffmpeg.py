"""Local FFmpeg and FFprobe executable discovery."""

import os
from dataclasses import dataclass
from pathlib import Path

from ai_film_studio.domain.errors import DependencyError


@dataclass(frozen=True, slots=True)
class FFmpegExecutables:
    """Resolved paths to local media executables."""

    ffmpeg: Path
    ffprobe: Path


class FFmpegDiscovery:
    """Discover configured or installed media executables."""

    def discover(
        self,
        *,
        ffmpeg_path: Path | None = None,
        ffprobe_path: Path | None = None,
    ) -> FFmpegExecutables:
        """Resolve both required media executables."""
        return FFmpegExecutables(
            ffmpeg=self._discover_executable("ffmpeg", ffmpeg_path),
            ffprobe=self._discover_executable("ffprobe", ffprobe_path),
        )

    def _discover_executable(
        self,
        name: str,
        explicit_path: Path | None,
    ) -> Path:
        """Prefer explicit configuration over PATH lookup."""
        if explicit_path is not None:
            return self._validate_executable(explicit_path, name)

        filename = f"{name}.exe" if os.name == "nt" else name

        for entry in os.environ.get("PATH", "").split(os.pathsep):
            if not entry.strip():
                continue

            directory = Path(entry.strip('"'))

            if not directory.is_absolute():
                continue

            if directory.drive.startswith("\\\\"):
                continue

            candidate = directory / filename

            try:
                return self._validate_executable(candidate, name)
            except DependencyError:
                continue

        raise DependencyError(
            f"{name} executable was not found in PATH. Configure an absolute path to {filename}."
        )

    def _validate_executable(
        self,
        path: Path,
        name: str,
    ) -> Path:
        """Validate and resolve an executable file path."""
        if not path.is_absolute():
            raise DependencyError(f"{name} executable path must be absolute: {path}")

        if path.drive.startswith("\\\\"):
            raise DependencyError(f"{name} network or device paths are unsupported: {path}")

        try:
            resolved = path.resolve(strict=True)

            if resolved.drive.startswith("\\\\"):
                raise DependencyError(f"{name} resolved to an unsupported path: {resolved}")

            if not resolved.is_file():
                raise DependencyError(f"{name} path is not a file: {resolved}")

            if os.name == "nt" and resolved.suffix.lower() != ".exe":
                raise DependencyError(f"{name} must be an .exe file on Windows: {resolved}")

            if not os.access(resolved, os.X_OK):
                raise DependencyError(f"{name} is not executable: {resolved}")

        except (OSError, RuntimeError, ValueError) as exc:
            raise DependencyError(f"Invalid {name} executable path: {path}") from exc

        return resolved
