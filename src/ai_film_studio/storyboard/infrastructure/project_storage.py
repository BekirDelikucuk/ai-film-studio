"""Bounded project storage with local path authorization and atomic publication."""

import os
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path, PureWindowsPath

from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    PersistenceError,
    ProtectedOutputError,
)
from ai_film_studio.storyboard.domain.json_codec import MAX_DOCUMENT_BYTES, decode_json
from ai_film_studio.storyboard.infrastructure.resource_coordination import _inspect_local, _mkdir

_INVALID_WINDOWS_CHARS = frozenset('<>:"|?*\\')


def _components(reference: str) -> tuple[str, ...]:
    parts = tuple(reference.split("/"))
    for part in parts:
        if (
            not part
            or part in {".", ".."}
            or part.endswith((" ", "."))
            or any(
                character in _INVALID_WINDOWS_CHARS or ord(character) < 32 or ord(character) == 127
                for character in part
            )
            or PureWindowsPath(part).is_reserved()
        ):
            raise PersistenceError("Reference contains an unsafe Windows path component.")
    return parts


class ProjectStorage:
    """Read project inputs and publish only within approved managed directories."""

    def __init__(self, project_root: Path) -> None:
        _inspect_local(project_root)
        if not project_root.is_dir():
            raise PersistenceError("Storage requires an existing local project directory.")
        self.root = project_root.resolve(strict=True)

    def resolve(self, reference: str, *, for_write: bool = False) -> Path:
        """Authorize a relative path without following links or reparse points."""
        parts = _components(reference)
        if for_write and not (
            (len(parts) >= 2 and parts[0] == ".storyboard")
            or (
                len(parts) >= 3
                and parts[:2] in {("creative", "approvals"), ("creative", "revisions")}
            )
        ):
            raise PersistenceError("Only managed storyboard destinations can be modified.")
        candidate = self.root.joinpath(*parts)
        _inspect_local(candidate)
        if not candidate.resolve(strict=False).is_relative_to(self.root):
            raise PersistenceError("Reference is outside the project root.")
        return candidate

    def read_bytes(self, reference: str) -> bytes:
        """Read a bounded local document."""
        path = self.resolve(reference)
        try:
            with path.open("rb") as handle:
                data = handle.read(MAX_DOCUMENT_BYTES + 1)
        except FileNotFoundError:
            raise
        except OSError as exc:
            raise PersistenceError(f"Cannot read project document: {reference}") from exc
        if len(data) > MAX_DOCUMENT_BYTES:
            raise PersistenceError("Project document exceeds the byte limit.")
        return data

    def read_json(self, reference: str) -> object:
        """Read and decode a bounded strict JSON document."""
        try:
            return decode_json(self.read_bytes(reference))
        except CreativeValidationError as exc:
            raise PersistenceError(f"Invalid project JSON document: {reference}") from exc

    def replace_json(self, reference: str, value: object) -> None:
        """Atomically replace an authorized mutable JSON record."""
        parts = _components(reference)
        if (
            len(parts) < 3
            or parts[0] != ".storyboard"
            or not (
                parts[1] in {"cache", "executions"}
                or (parts[1] == "jobs" and len(parts) == 4 and parts[3] == "history.json")
                or (
                    len(parts) == 4
                    and parts[1] == "narrative-edits"
                    and re.fullmatch(r"edit-[a-f0-9]{32}", parts[2]) is not None
                    and parts[3] == "intent.json"
                )
            )
        ):
            raise ProtectedOutputError("The destination is not an authorized mutable record.")
        self._write_file(reference, _serialize(value), replace=True)

    def publish_json(self, reference: str, value: object) -> None:
        """Publish an immutable JSON record without replacing an existing path."""
        self._write_file(reference, _serialize(value), replace=False)

    def publish_bytes(self, reference: str, payload: bytes) -> None:
        """Publish bounded immutable diagnostic or operational bytes."""
        self._write_file(reference, payload, replace=False)

    def _write_file(self, reference: str, payload: bytes, *, replace: bool) -> None:
        if len(payload) > MAX_DOCUMENT_BYTES:
            raise PersistenceError("Project document exceeds the byte limit.")
        path = self.resolve(reference, for_write=True)
        _mkdir(path.parent)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=path.parent, suffix=".tmp", delete=False
            ) as handle:
                temp_path = Path(handle.name)
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            if temp_path.read_bytes() != payload:
                raise PersistenceError("Staged project content failed byte verification.")
            self.resolve(reference, for_write=True)
            if replace:
                os.replace(temp_path, path)
            else:
                _publish_exclusive(temp_path, path)
        except OSError as exc:
            raise PersistenceError(f"Cannot publish project document: {reference}") from exc
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def publish_directory(self, reference: str, files: Mapping[str, bytes]) -> None:
        """Publish a complete immutable group of bounded files with one Windows rename."""
        path = self.resolve(reference, for_write=True)
        if not files or len(files) > 256:
            raise PersistenceError("A published directory requires 1 to 256 files.")
        seen: set[str] = set()
        for name, data in files.items():
            parts = _components(name)
            if len(parts) != 1 or name.casefold() in seen or len(data) > MAX_DOCUMENT_BYTES:
                raise PersistenceError(
                    "Directory content has an unsafe, repeated or oversized entry."
                )
            seen.add(name.casefold())
        _mkdir(path.parent)
        try:
            with tempfile.TemporaryDirectory(dir=path.parent, prefix=".publish-") as temporary:
                staging = Path(temporary)
                for name, data in files.items():
                    destination = staging / name
                    with destination.open("xb") as handle:
                        handle.write(data)
                        handle.flush()
                        os.fsync(handle.fileno())
                    if destination.read_bytes() != data:
                        raise PersistenceError("Staged directory entry failed byte verification.")
                self.resolve(reference, for_write=True)
                _publish_exclusive(staging, path)
        except OSError as exc:
            raise PersistenceError(f"Cannot publish project directory: {reference}") from exc


def _serialize(value: object) -> bytes:
    try:
        return canonical_json(value)
    except CreativeValidationError as exc:
        raise PersistenceError("Cannot serialize a valid project JSON document.") from exc


def _publish_exclusive(staging: Path, path: Path) -> None:
    if os.name != "nt":
        raise PersistenceError("Exclusive project publication requires Windows.")
    try:
        os.rename(staging, path)
    except FileExistsError as exc:
        raise ProtectedOutputError(
            f"Immutable project destination already exists: {path.name}"
        ) from exc
