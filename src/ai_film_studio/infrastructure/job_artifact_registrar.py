"""Register verified persistent job-owned audiovisual artifacts."""

from datetime import UTC, datetime
from pathlib import Path
from threading import Event

from pydantic import ValidationError

from ai_film_studio.application.ports import CachedMediaValidator
from ai_film_studio.domain.errors import (
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    canonical_duration,
)
from ai_film_studio.infrastructure.cache_keys import hash_file


class LocalJobArtifactRegistrar:
    """Verify and describe job-owned media without shared caching.

    The caller must authorize the persistent artifact path.
    """

    def __init__(
        self,
        validator: CachedMediaValidator,
    ) -> None:
        self._validator = validator

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Job artifact registration cancelled.")

    def register(
        self,
        path: Path,
        *,
        shot_id: str,
        cache_key: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        cancel_event: Event | None = None,
    ) -> RenderArtifact:
        self._check_cancelled(cancel_event)

        if not isinstance(path, Path) or not path.is_absolute() or path.suffix.lower() != ".mkv":
            raise RenderError("Job artifact requires an absolute local MKV path.")

        if type(expected_frames) is not int or expected_frames <= 0:
            raise RenderError("Job artifact requires a positive frame count.")

        original_hash = hash_file(
            path,
            cancel_event=cancel_event,
        )

        try:
            metadata = path.stat()

            artifact = RenderArtifact(
                shot_id=shot_id,
                cache_key=cache_key,
                file_path=str(path),
                file_hash=original_hash,
                frame_count=expected_frames,
                duration_seconds=canonical_duration(expected_frames),
                file_size_bytes=metadata.st_size,
                renderer_version=renderer_version,
                ffmpeg_version=ffmpeg_version,
                created_at=datetime.now(UTC),
            )

        except (OSError, ValidationError, ValueError) as exc:
            raise RenderError(f"Cannot register job artifact: {path}") from exc

        self._validator.validate_cached(
            path,
            expected_frames=expected_frames,
            profile=profile,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

        if (
            hash_file(
                path,
                cancel_event=cancel_event,
            )
            != original_hash
        ):
            raise RenderError("Job artifact changed during verification.")

        try:
            current = path.stat()

        except OSError as exc:
            raise RenderError("Cannot inspect verified job artifact.") from exc

        if (
            current.st_size != metadata.st_size
            or current.st_dev != metadata.st_dev
            or current.st_ino != metadata.st_ino
            or current.st_mtime_ns != metadata.st_mtime_ns
            or current.st_ctime_ns != metadata.st_ctime_ns
        ):
            raise RenderError("Job artifact identity changed during verification.")

        self._check_cancelled(cancel_event)

        return artifact
