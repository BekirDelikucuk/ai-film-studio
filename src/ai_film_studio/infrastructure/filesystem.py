"""Secure local filesystem adapters for AI Film Studio."""

import stat
from pathlib import Path, PureWindowsPath

from ai_film_studio.domain.errors import (
    AssetValidationError,
    UnsafePathError,
)

_INVALID_WINDOWS_CHARS = frozenset('<>:"|?*')


def _validate_relative_path(value: str) -> Path:
    """Validate Windows-compatible relative path syntax.

    This function performs lexical validation only.
    It does not access the filesystem or resolve symbolic links.

    Raises:
        UnsafePathError: If the supplied path is unsafe.
    """
    if not value or not value.strip():
        raise UnsafePathError("Path cannot be empty.")

    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise UnsafePathError("Control characters are not allowed in paths.")

    windows_path = PureWindowsPath(value)

    if windows_path.drive or windows_path.root:
        raise UnsafePathError("Absolute, rooted and drive-relative paths are not allowed.")

    normalized = value.replace("\\", "/")
    components = normalized.split("/")

    for component in components:
        if not component:
            raise UnsafePathError("Empty path components are not allowed.")

        if not component.strip():
            raise UnsafePathError("Whitespace-only path components are not allowed.")

        if component in {".", ".."}:
            raise UnsafePathError("Current-directory and parent traversal are not allowed.")

        if component.endswith((" ", ".")):
            raise UnsafePathError("Path components cannot end with a space or period.")

        if any(char in _INVALID_WINDOWS_CHARS for char in component):
            raise UnsafePathError("Invalid Windows filename characters are not allowed.")

        if PureWindowsPath(component).is_reserved():
            raise UnsafePathError(f"Reserved Windows filename: {component}")

    return Path(*components)


def _reject_reparse_point(path: Path) -> None:
    """Reject symbolic links and detectable reparse points."""
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise UnsafePathError(f"Cannot safely inspect path: {path}") from exc

    if stat.S_ISLNK(metadata.st_mode):
        raise UnsafePathError(f"Symbolic links are not allowed: {path}")

    attributes = getattr(metadata, "st_file_attributes", 0)

    if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise UnsafePathError(f"Reparse points are not allowed: {path}")


def _ensure_contained(path: Path, root: Path) -> None:
    """Require a path to remain within its authorized root."""
    if not path.is_relative_to(root):
        raise UnsafePathError(f"Path is outside the authorized root: {path}")


def _validate_root(path: Path) -> Path:
    """Validate an existing local root directory."""
    if not path.is_absolute():
        raise UnsafePathError(f"Root directory must be absolute: {path}")

    if path.drive.startswith("\\\\"):
        raise UnsafePathError(f"Network roots are not allowed: {path}")

    if ".." in path.parts:
        raise UnsafePathError(f"Root directory cannot contain traversal: {path}")

    for component in (*reversed(path.parents), path):
        _reject_reparse_point(component)

    try:
        resolved = path.resolve(strict=True)

        if not resolved.is_dir():
            raise AssetValidationError(f"Root is not a directory: {path}")

    except (OSError, RuntimeError) as exc:
        raise AssetValidationError(f"Invalid or inaccessible root directory: {path}") from exc

    return resolved


class LocalPathResolver:
    """Resolve local assets and outputs within authorized roots."""

    def __init__(
        self,
        project_root: Path,
        asset_root: Path,
        output_root: Path,
    ) -> None:
        self._project_root = _validate_root(project_root)
        self._asset_root = _validate_root(asset_root)
        self._output_root = _validate_root(output_root)

        _ensure_contained(
            self._asset_root,
            self._project_root,
        )
        _ensure_contained(
            self._output_root,
            self._project_root,
        )

        if self._asset_root.is_relative_to(self._output_root) or self._output_root.is_relative_to(
            self._asset_root
        ):
            raise UnsafePathError("Asset and output roots must not overlap.")

    def _inspect_path(
        self,
        candidate: Path,
        root: Path,
        *,
        must_exist: bool,
    ) -> Path:
        """Inspect path components before resolving the candidate."""
        _ensure_contained(candidate, root)

        for component in (*reversed(candidate.parents), candidate):
            _reject_reparse_point(component)

        try:
            resolved = candidate.resolve(strict=must_exist)
        except (OSError, RuntimeError) as exc:
            raise AssetValidationError(f"Cannot resolve local path: {candidate}") from exc

        _ensure_contained(resolved, root)

        return resolved

    def resolve_asset(self, relative_path: str) -> Path:
        """Resolve an existing readable local asset file."""
        relative = _validate_relative_path(relative_path)
        candidate = self._project_root / relative

        resolved = self._inspect_path(
            candidate,
            self._asset_root,
            must_exist=True,
        )

        try:
            if not resolved.is_file():
                raise AssetValidationError(f"Asset is not a regular file: {resolved}")

            with resolved.open("rb") as stream:
                stream.read(1)

        except OSError as exc:
            raise AssetValidationError(f"Asset is not readable: {resolved}") from exc

        return resolved

    def resolve_output(self, relative_path: str) -> Path:
        """Resolve an output path without creating or modifying files."""
        relative = _validate_relative_path(relative_path)
        candidate = self._output_root / relative

        resolved = self._inspect_path(
            candidate,
            self._output_root,
            must_exist=False,
        )

        if resolved == self._output_root:
            raise UnsafePathError("Output must be a file path.")

        try:
            for parent in resolved.parents:
                if parent == self._output_root:
                    break

                if parent.exists() and not parent.is_dir():
                    raise UnsafePathError(f"Output parent is not a directory: {parent}")

            if resolved.exists() and not resolved.is_file():
                raise UnsafePathError(f"Output is not a regular file: {resolved}")

        except OSError as exc:
            raise UnsafePathError(f"Cannot inspect output path: {resolved}") from exc

        return resolved
