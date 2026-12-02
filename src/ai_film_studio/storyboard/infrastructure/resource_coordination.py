"""Local Windows locks and minimal atomic shared-state storage."""

import errno
import json
import msvcrt
import os
import re
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    PersistenceError,
    ResourceBusyError,
)
from ai_film_studio.storyboard.domain.json_codec import MAX_DOCUMENT_BYTES, decode_json


def _inspect_local(path: Path) -> None:
    if not path.is_absolute() or path.drive.startswith("\\") or ".." in path.parts:
        raise PersistenceError("State paths must be absolute local paths without traversal.")
    for component in (*reversed(path.parents), path):
        try:
            metadata = component.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise PersistenceError(f"Cannot inspect local path: {component}") from exc
        if stat.S_ISLNK(metadata.st_mode) or (
            getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise PersistenceError(f"State path contains a link or reparse point: {component}")
        if component == path and stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1:
            raise PersistenceError(f"State path is a multiply linked file: {component}")


def _mkdir(path: Path) -> None:
    _inspect_local(path)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise PersistenceError(f"Cannot create local state directory: {path}") from exc
    _inspect_local(path)


def shared_state_directory(local_appdata: str | None) -> Path:
    """Resolve the configured Windows per-user state location."""
    if not local_appdata:
        raise PersistenceError("LOCALAPPDATA must point to an existing local directory.")
    root = Path(local_appdata)
    try:
        _inspect_local(root)
        if not root.is_dir():
            raise PersistenceError("Configured directory does not exist.")
        directory = root.resolve(strict=True) / "AI Film Studio" / "storyboard"
        _inspect_local(directory)
        return directory
    except (OSError, RuntimeError, PersistenceError) as exc:
        raise PersistenceError("LOCALAPPDATA is not a usable local state directory.") from exc


@contextmanager
def _exclusive_lock(path: Path) -> Iterator[None]:
    _mkdir(path.parent)
    _inspect_local(path)
    try:
        stream = path.open("a+b")
    except OSError as exc:
        raise PersistenceError(f"Cannot open lock file: {path}") from exc
    with stream:
        try:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise ResourceBusyError(f"Another process holds the lock: {path.name}") from exc
            raise PersistenceError(f"Cannot acquire lock file: {path}") from exc
        yield


class ResourceCoordinator:
    """Acquire project and shared locks in the prescribed order."""

    def __init__(self, state_directory: Path | None) -> None:
        if state_directory is not None:
            _inspect_local(state_directory)
        self._state_directory = state_directory

    @property
    def state_directory(self) -> Path:
        if self._state_directory is None:
            raise PersistenceError("Shared resource state is not configured for this operation.")
        return self._state_directory

    @contextmanager
    def project_lock(self, project_root: Path) -> Iterator[None]:
        _inspect_local(project_root)
        if not project_root.is_dir():
            raise PersistenceError("Project lock requires an existing project root.")
        project_root = project_root.resolve(strict=True)
        if self._state_directory is not None:
            state_directory = self._state_directory.resolve()
            if state_directory.is_relative_to(project_root) or project_root.is_relative_to(
                state_directory
            ):
                raise PersistenceError("Shared resource state must be outside project directories.")
        with _exclusive_lock(project_root / ".storyboard" / "locks" / "write.lock"):
            yield

    @contextmanager
    def shared_lock(self) -> Iterator[None]:
        with _exclusive_lock(self.state_directory / "resource.lock"):
            yield

    @contextmanager
    def project_and_shared(self, project_root: Path) -> Iterator[None]:
        with self.project_lock(project_root), self.shared_lock():
            yield


def _record_path(state_directory: Path, filename: str) -> Path:
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.json", filename) is None:
        raise PersistenceError("Shared state requires a safe JSON filename.")
    if Path(filename).is_reserved():
        raise PersistenceError("Shared state filename is reserved on Windows.")
    path = state_directory / filename
    _inspect_local(path)
    return path


def read_shared_payload(state_directory: Path, filename: str) -> bytes | None:
    """Read bounded raw bytes while holding the shared lock."""
    path = _record_path(state_directory, filename)
    try:
        with path.open("rb") as handle:
            payload = handle.read(MAX_DOCUMENT_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise PersistenceError(f"Cannot read shared state record: {filename}") from exc
    if len(payload) > MAX_DOCUMENT_BYTES:
        raise PersistenceError(f"Shared state record exceeds the byte limit: {filename}")
    return payload


def read_shared_json(state_directory: Path, filename: str) -> object | None:
    """Read a bounded shared record while holding the shared lock."""
    payload = read_shared_payload(state_directory, filename)
    if payload is None:
        return None
    try:
        value = decode_json(payload)
    except CreativeValidationError as exc:
        raise PersistenceError(f"Cannot read shared state record: {filename}") from exc
    if not isinstance(value, dict):
        raise PersistenceError(f"Shared state must be a JSON object: {filename}")
    return value


def _encode_record(data: dict[str, object]) -> bytes:
    try:
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode(
            "utf-8"
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise PersistenceError("Shared state must be strict UTF-8 JSON.") from exc


def replace_shared_json(state_directory: Path, filename: str, data: dict[str, object]) -> None:
    """Atomically replace a bounded record while holding the shared lock."""
    _publish_shared(state_directory, filename, _encode_record(data), replace=True)


def archive_shared_payload(state_directory: Path, filename: str, payload: bytes) -> None:
    """Publish immutable evidence without replacing any existing file."""
    _publish_shared(state_directory, filename, payload, replace=False)


def archive_shared_json(state_directory: Path, filename: str, data: dict[str, object]) -> None:
    archive_shared_payload(state_directory, filename, _encode_record(data))


def clear_shared_record(state_directory: Path, filename: str) -> None:
    """Clear a shared record after preserving its evidence under the shared lock."""
    path = _record_path(state_directory, filename)
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise PersistenceError(f"Cannot clear archived shared record: {filename}") from exc


def _publish_shared(state_directory: Path, filename: str, payload: bytes, *, replace: bool) -> None:
    path = _record_path(state_directory, filename)
    if len(payload) > MAX_DOCUMENT_BYTES:
        raise PersistenceError("Shared record exceeds the byte limit.")
    temp_path: Path | None = None
    try:
        try:
            with tempfile.NamedTemporaryFile(
                dir=path.parent, suffix=".tmp", delete=False
            ) as handle:
                temp_path = Path(handle.name)
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            _inspect_local(path)
            if replace:
                os.replace(temp_path, path)
            else:
                os.link(temp_path, path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
    except OSError as exc:
        raise PersistenceError(f"Cannot publish shared state record: {filename}") from exc
