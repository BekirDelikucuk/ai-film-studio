"""Atomic local persistence for immutable render job manifests."""

import os
import stat
from pathlib import Path, PureWindowsPath
from threading import Event
from uuid import uuid4

from ai_film_studio.domain.errors import (
    ManifestConflictError,
    ManifestError,
    ProcessCancelledError,
    UnsafePathError,
)
from ai_film_studio.domain.manifest_policy import (
    validate_initial_job,
    validate_job_update,
)
from ai_film_studio.domain.render_job import RenderJob
from ai_film_studio.infrastructure.manifest_codec import (
    MAX_MANIFEST_BYTES,
    decode_manifest,
    encode_manifest,
    validate_job_id,
    validate_snapshot,
)

_INVALID_CHARS = frozenset('<>:"|?*')


class LocalJobManifestRepository:
    """Persist validated render job snapshots atomically.

    The supplied root must be authorized by the application.
    A trusted local sequential single-writer workflow is assumed.
    """

    def __init__(self, root: Path) -> None:

        self._validate_path(root)

        self._root = root

        self._ensure_directory(
            root,
            create=True,
        )

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Manifest operation cancelled.")

    @staticmethod
    def _validate_path(path: Path) -> None:

        if not isinstance(path, Path) or not path.is_absolute() or path.drive.startswith("\\\\"):
            raise UnsafePathError("Expected an absolute local manifest path.")

        for component in path.parts[1:]:
            if (
                component in (".", "..")
                or not component.strip()
                or component.endswith((" ", "."))
                or any(ord(char) < 32 or ord(char) == 127 for char in component)
                or any(char in _INVALID_CHARS for char in component)
                or PureWindowsPath(component).is_reserved()
            ):
                raise UnsafePathError(f"Unsafe manifest path component: {component}")

    @staticmethod
    def _inspect(
        path: Path,
    ) -> os.stat_result | None:

        try:
            metadata = path.lstat()

        except FileNotFoundError:
            return None

        except OSError as exc:
            raise ManifestError(f"Cannot inspect manifest path: {path}") from exc

        if (
            stat.S_ISLNK(metadata.st_mode)
            or getattr(
                metadata,
                "st_file_attributes",
                0,
            )
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise UnsafePathError(f"Unsafe manifest symbolic link or reparse point: {path}")

        return metadata

    def _ensure_directory(
        self,
        path: Path,
        *,
        create: bool,
    ) -> bool:

        self._validate_path(path)

        for component in (
            *reversed(path.parents),
            path,
        ):
            metadata = self._inspect(component)

            if metadata is None:
                if not create:
                    return False

                try:
                    component.mkdir(exist_ok=True)

                except OSError as exc:
                    raise ManifestError(f"Cannot create manifest directory: {component}") from exc

                metadata = self._inspect(component)

            if metadata is None or not stat.S_ISDIR(metadata.st_mode):
                raise UnsafePathError(f"Expected a safe manifest directory: {component}")

        return True

    def _manifest_path(
        self,
        job_id: str,
    ) -> Path:

        safe_id = validate_job_id(job_id)

        return self._root / safe_id / "manifest.json"

    def _file_metadata(
        self,
        path: Path,
    ) -> os.stat_result | None:

        self._validate_path(path)

        if not self._ensure_directory(
            path.parent,
            create=False,
        ):
            return None

        metadata = self._inspect(path)

        if metadata is not None and not stat.S_ISREG(metadata.st_mode):
            raise UnsafePathError(f"Expected a regular manifest file: {path}")

        return metadata

    @staticmethod
    def _signature(
        metadata: os.stat_result,
    ) -> tuple[int, int, int, int, int]:

        return (
            metadata.st_dev,
            metadata.st_ino,
            metadata.st_size,
            metadata.st_mtime_ns,
            metadata.st_ctime_ns,
        )

    def _read_snapshot(
        self,
        path: Path,
        *,
        job_id: str,
        cancel_event: Event | None,
    ) -> RenderJob | None:

        self._check_cancelled(cancel_event)

        metadata = self._file_metadata(path)

        if metadata is None:
            return None

        if not (0 < metadata.st_size <= MAX_MANIFEST_BYTES):
            raise ManifestError("Invalid manifest file size.")

        signature = self._signature(metadata)

        try:
            with path.open("rb") as stream:
                if self._signature(os.fstat(stream.fileno())) != signature:
                    raise ManifestError("Manifest changed before reading.")

                content = stream.read(MAX_MANIFEST_BYTES + 1)

                if self._signature(os.fstat(stream.fileno())) != signature:
                    raise ManifestError("Manifest changed during reading.")

        except OSError as exc:
            raise ManifestError("Cannot read manifest file.") from exc

        if len(content) != metadata.st_size:
            raise ManifestError("Manifest size changed during reading.")

        after = self._file_metadata(path)

        if after is None or self._signature(after) != signature:
            raise ManifestError("Manifest identity changed during reading.")

        self._check_cancelled(cancel_event)

        result = decode_manifest(
            content,
            expected_job_id=job_id,
        )

        self._check_cancelled(cancel_event)

        return result

    def load(
        self,
        job_id: str,
        *,
        cancel_event: Event | None = None,
    ) -> RenderJob | None:
        """Load a validated manifest or return None when absent."""

        self._check_cancelled(cancel_event)

        path = self._manifest_path(job_id)

        return self._read_snapshot(
            path,
            job_id=job_id,
            cancel_event=cancel_event,
        )

    def _publish(
        self,
        job: RenderJob,
        *,
        previous: RenderJob | None,
        cancel_event: Event | None,
    ) -> None:

        self._check_cancelled(cancel_event)

        content = encode_manifest(job)

        target = self._manifest_path(job.job_id)

        if not self._ensure_directory(
            target.parent,
            create=previous is None,
        ):
            raise ManifestConflictError("Manifest directory is missing.")

        temporary = target.parent / (f".manifest-{uuid4().hex}.tmp")

        owned = False
        committed = False

        try:
            self._check_cancelled(cancel_event)

            with temporary.open("xb") as stream:
                owned = True

                stream.write(content)

                stream.flush()
                os.fsync(stream.fileno())

            staged = self._read_snapshot(
                temporary,
                job_id=job.job_id,
                cancel_event=cancel_event,
            )

            if staged != job:
                raise ManifestError("Staged manifest read-back mismatch.")

            current = self.load(
                job.job_id,
                cancel_event=cancel_event,
            )

            if current != previous:
                raise ManifestConflictError("Stored manifest differs from expected previous state.")

            if not self._ensure_directory(
                target.parent,
                create=False,
            ):
                raise ManifestConflictError("Manifest publication directory disappeared.")

            staged_metadata = self._file_metadata(temporary)

            if staged_metadata is None:
                raise ManifestError("Staged manifest disappeared.")

            existing = self._file_metadata(target)

            if previous is None and existing is not None:
                raise ManifestConflictError("Manifest already exists.")

            if previous is not None and existing is None:
                raise ManifestConflictError("Manifest disappeared before update.")

            self._check_cancelled(cancel_event)

            # Publication commit point.
            if previous is None:
                os.link(
                    temporary,
                    target,
                )

            else:
                os.replace(
                    temporary,
                    target,
                )

            committed = True

        except FileExistsError as exc:
            raise ManifestConflictError("Manifest publication destination already exists.") from exc

        except OSError as exc:
            raise ManifestError("Atomic manifest publication failed.") from exc

        finally:
            if owned:
                try:
                    temporary.unlink(missing_ok=True)

                except OSError as exc:
                    # A successful commit must not be reported as
                    # an unsuccessful publication due to cleanup.
                    if not committed:
                        raise ManifestError("Cannot remove staged manifest.") from exc

    def create(
        self,
        job: RenderJob,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Create a new pending job without replacement."""

        self._check_cancelled(cancel_event)

        validated = validate_snapshot(job)

        validate_initial_job(validated)

        if (
            self.load(
                validated.job_id,
                cancel_event=cancel_event,
            )
            is not None
        ):
            raise ManifestConflictError("Manifest already exists.")

        self._publish(
            validated,
            previous=None,
            cancel_event=cancel_event,
        )

    def update(
        self,
        previous_job: RenderJob,
        updated_job: RenderJob,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Atomically publish one authorized job state change."""

        self._check_cancelled(cancel_event)

        previous = validate_snapshot(previous_job)

        updated = validate_snapshot(updated_job)

        validate_job_update(
            previous,
            updated,
        )

        current = self.load(
            previous.job_id,
            cancel_event=cancel_event,
        )

        if current != previous:
            raise ManifestConflictError("Manifest update requires the current stored snapshot.")

        self._publish(
            updated,
            previous=previous,
            cancel_event=cancel_event,
        )
