"""Application provider contracts for AI Film Studio."""

from pathlib import Path
from threading import Event
from typing import Protocol

from ai_film_studio.domain.media import MediaMetadata


class PathResolver(Protocol):
    """Resolve local paths within configured project boundaries."""

    def resolve_asset(self, relative_path: str) -> Path:
        """Resolve an existing local input asset.

        Raises:
            UnsafePathError: If the path violates filesystem boundaries.
            AssetValidationError: If the asset is missing or inaccessible.
        """
        ...

    def resolve_output(self, relative_path: str) -> Path:
        """Resolve a local output path within authorized boundaries.

        This operation does not create directories, write files,
        or authorize overwriting existing files.

        Raises:
            UnsafePathError: If the path violates filesystem boundaries.
        """
        ...


class ImageValidator(Protocol):
    """Validate local PNG and JPEG image assets."""

    def validate(self, path: Path) -> None:
        """Validate image format and integrity.

        Raises:
            AssetValidationError: If the image is invalid,
                unsupported, inaccessible or corrupted.
        """
        ...


class AudioValidator(Protocol):
    """Validate local WAV audio assets."""

    def validate(
        self,
        path: Path,
        *,
        duration_frames: int,
    ) -> None:
        """Validate WAV integrity and duration.

        The maximum permitted duration is defined by
        duration_frames at 24 FPS.

        Shorter audio is accepted. Audio padding belongs
        to the rendering stage.

        Raises:
            AssetValidationError: If the audio is invalid,
                inaccessible or longer than the shot duration.
        """
        ...


class MediaProbe(Protocol):
    """Inspect metadata for existing local media files."""

    def inspect(
        self,
        path: Path,
        *,
        count_frames: bool = False,
        cancel_event: Event | None = None,
    ) -> MediaMetadata:
        """Inspect container and stream metadata.

        Raises:
            MediaValidationError: If inspection or parsing fails.
            ProcessTimeoutError: If inspection exceeds its timeout.
            ProcessCancelledError: If inspection is cancelled.
        """
        ...


class MediaDecodeValidator(Protocol):
    """Verify full decoding of local video and audio streams."""

    def validate(
        self,
        path: Path,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify media decodability without modifying the file.

        Raises:
            MediaValidationError: If decoding fails.
            ProcessTimeoutError: If decoding exceeds its timeout.
            ProcessCancelledError: If decoding is cancelled.
        """
        ...
