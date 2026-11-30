"""Protected atomic publication of verified local MP4 files."""

import os
import stat
from pathlib import Path, PureWindowsPath
from threading import Event

from ai_film_studio.domain.errors import (
    OutputExistsError,
    ProcessCancelledError,
    RenderError,
    UnsafePathError,
)

_INVALID_CHARS = frozenset('<>:"|?*')


class AtomicOutputPublisher:
    """Publish verified media without unsafe overwrite fallback.

    Filesystem root authorization and media verification must
    be completed by the caller before publication.
    """

    def prepare(
        self,
        output_path: Path,
        *,
        overwrite: bool = False,
        cancel_event: Event | None = None,
    ) -> Path:
        """Validate the output path before expensive media work."""

        self._check_cancelled(cancel_event)
        self._validate_overwrite(overwrite)

        target = self._validate_path(
            output_path,
            must_exist=False,
        )

        existing = self._regular_file_exists(target)

        if existing and not overwrite:
            raise OutputExistsError(f"Output already exists: {target}")

        self._check_cancelled(cancel_event)

        return target

    def publish(
        self,
        source_path: Path,
        output_path: Path,
        *,
        overwrite: bool = False,
        cancel_event: Event | None = None,
    ) -> Path:
        """Atomically publish an already verified staged file."""

        self._check_cancelled(cancel_event)
        self._validate_overwrite(overwrite)

        source = self._validate_path(
            source_path,
            must_exist=True,
        )

        target = self.prepare(
            output_path,
            overwrite=overwrite,
            cancel_event=cancel_event,
        )

        if source == target:
            raise UnsafePathError("Publication source and target are identical.")

        try:
            source_metadata = source.lstat()

            if source_metadata.st_size <= 0:
                raise RenderError("Cannot publish an empty staged output.")

            parent_metadata = target.parent.stat()

            if source_metadata.st_dev != parent_metadata.st_dev:
                raise UnsafePathError("Publication requires the same filesystem.")

            existing = self._regular_file_exists(target)

            if existing:
                if os.path.samefile(source, target):
                    raise UnsafePathError("Publication source aliases the destination.")

                if not overwrite:
                    raise OutputExistsError(f"Output already exists: {target}")

            # Repeat path checks after examining filesystem identity.
            self._validate_path(
                source,
                must_exist=True,
            )

            self._validate_path(
                target,
                must_exist=False,
            )

            self._check_cancelled(cancel_event)

            # This is the publication commit point.
            # Do not raise cancellation after successful publication.
            if existing:
                os.replace(source, target)
            else:
                os.link(source, target)

        except FileExistsError as exc:
            raise OutputExistsError(f"Output already exists: {target}") from exc

        except OSError as exc:
            raise RenderError(f"Atomic output publication failed: {exc}") from exc

        return target

    @staticmethod
    def _validate_overwrite(overwrite: bool) -> None:
        """Require explicit boolean overwrite authorization."""

        if type(overwrite) is not bool:
            raise UnsafePathError("Overwrite authorization must be a boolean.")

    @staticmethod
    def _inspect_component(path: Path) -> None:
        """Reject symbolic links and detectable reparse points."""

        try:
            metadata = path.lstat()

        except FileNotFoundError:
            return

        except OSError as exc:
            raise UnsafePathError(f"Cannot safely inspect publication path: {path}") from exc

        if stat.S_ISLNK(metadata.st_mode):
            raise UnsafePathError(f"Symbolic links are not allowed: {path}")

        attributes = getattr(
            metadata,
            "st_file_attributes",
            0,
        )

        if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise UnsafePathError(f"Reparse points are not allowed: {path}")

    @staticmethod
    def _regular_file_exists(path: Path) -> bool:
        """Return whether a safe regular file exists."""

        try:
            metadata = path.lstat()

        except FileNotFoundError:
            return False

        except OSError as exc:
            raise UnsafePathError(f"Cannot inspect publication file: {path}") from exc

        attributes = getattr(
            metadata,
            "st_file_attributes",
            0,
        )

        if not stat.S_ISREG(metadata.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise UnsafePathError(f"Publication path is not a safe regular file: {path}")

        return True

    @staticmethod
    def _validate_lexical_path(path: Path) -> None:
        """Reject unsafe local publication path syntax."""

        if not isinstance(path, Path):
            raise UnsafePathError("Publication path must be a Path.")

        if not path.is_absolute():
            raise UnsafePathError("Publication path must be absolute.")

        if path.drive.startswith("\\\\"):
            raise UnsafePathError("Network publication paths are not allowed.")

        if path.suffix.lower() != ".mp4":
            raise UnsafePathError("Publication path must use the MP4 extension.")

        for component in path.parts[1:]:
            if (
                component in (".", "..")
                or not component.strip()
                or component.endswith((" ", "."))
                or any(ord(char) < 32 or ord(char) == 127 for char in component)
                or any(char in _INVALID_CHARS for char in component)
                or PureWindowsPath(component).is_reserved()
            ):
                raise UnsafePathError(f"Unsafe publication path component: {component}")

    def _validate_path(
        self,
        path: Path,
        *,
        must_exist: bool,
    ) -> Path:
        """Validate lexical and physical publication paths."""

        self._validate_lexical_path(path)

        for component in (
            *reversed(path.parents),
            path,
        ):
            self._inspect_component(component)

        try:
            parent = path.parent.resolve(strict=True)

            if parent.drive.startswith("\\\\") or not parent.is_dir():
                raise UnsafePathError(f"Invalid publication parent directory: {parent}")

            resolved = parent / path.name

        except (OSError, RuntimeError, ValueError) as exc:
            raise UnsafePathError(f"Cannot resolve publication path: {path}") from exc

        self._validate_lexical_path(resolved)

        for component in (
            *reversed(resolved.parents),
            resolved,
        ):
            self._inspect_component(component)

        existing = self._regular_file_exists(resolved)

        if must_exist and not existing:
            raise UnsafePathError(f"Staged publication source is missing: {resolved}")

        return resolved

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:
        """Reject cancellation before the publication commit point."""

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Output publication cancelled.")
