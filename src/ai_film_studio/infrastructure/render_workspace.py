"""Private local workspaces for sequential rendering attempts."""

import os
import shutil
import stat
from pathlib import Path, PureWindowsPath
from threading import Event

from ai_film_studio.application.validator import ValidatedShot
from ai_film_studio.domain.errors import (
    ProcessCancelledError,
    RenderError,
    UnsafePathError,
)
from ai_film_studio.infrastructure.cache_keys import hash_file
from ai_film_studio.infrastructure.manifest_codec import validate_job_id

COPY_CHUNK_BYTES = 1024 * 1024
_INVALID_CHARS = frozenset('<>:"|?*')


def _check_cancelled(
    cancel_event: Event | None,
) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise ProcessCancelledError("Render workspace operation cancelled.")


def _validate_local_path(path: Path) -> None:
    if not isinstance(path, Path) or not path.is_absolute() or path.drive.startswith("\\\\"):
        raise UnsafePathError("Expected an absolute local workspace path.")

    for component in path.parts[1:]:
        if (
            component in (".", "..")
            or not component.strip()
            or component.endswith((" ", "."))
            or any(ord(char) < 32 or ord(char) == 127 for char in component)
            or any(char in _INVALID_CHARS for char in component)
            or PureWindowsPath(component).is_reserved()
        ):
            raise UnsafePathError(f"Unsafe workspace path component: {component}")


def _inspect(path: Path) -> os.stat_result | None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise RenderError(f"Cannot inspect workspace path: {path}") from exc

    if (
        stat.S_ISLNK(metadata.st_mode)
        or getattr(
            metadata,
            "st_file_attributes",
            0,
        )
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise UnsafePathError(f"Unsafe workspace link or reparse point: {path}")

    return metadata


def _require_directory(path: Path) -> None:
    _validate_local_path(path)

    for component in (
        *reversed(path.parents),
        path,
    ):
        metadata = _inspect(component)

        if metadata is None or not stat.S_ISDIR(metadata.st_mode):
            raise UnsafePathError(f"Expected safe existing directory: {component}")


def _create_directory(path: Path) -> None:
    _require_directory(path.parent)
    _validate_local_path(path)

    if _inspect(path) is not None:
        raise RenderError(f"Workspace destination already exists: {path}")

    try:
        path.mkdir()
    except OSError as exc:
        raise RenderError(f"Cannot create workspace directory: {path}") from exc

    _require_directory(path)


def _shot_filename(index: int) -> str:
    if type(index) is not int or not 1 <= index <= 999999:
        raise RenderError("Shot index must be between 1 and 999999.")

    return f"shot-{index:06d}"


def _copy_snapshot(
    source: Path,
    target: Path,
    *,
    cancel_event: Event | None,
) -> None:
    _check_cancelled(cancel_event)

    _validate_local_path(source)
    _require_directory(source.parent)
    _require_directory(target.parent)

    metadata = _inspect(source)

    if metadata is None or not stat.S_ISREG(metadata.st_mode) or metadata.st_size <= 0:
        raise RenderError(f"Expected nonempty source asset: {source}")

    expected_size = metadata.st_size

    if _inspect(target) is not None:
        raise RenderError(f"Snapshot destination already exists: {target}")

    expected_hash = hash_file(
        source,
        cancel_event=cancel_event,
    )

    owned = False
    success = False

    try:
        with source.open("rb") as reader:
            with target.open("xb") as writer:
                owned = True
                remaining = expected_size

                while remaining:
                    _check_cancelled(cancel_event)

                    chunk = reader.read(min(COPY_CHUNK_BYTES, remaining))

                    if not chunk:
                        raise RenderError("Source became shorter during snapshot copy.")

                    writer.write(chunk)
                    remaining -= len(chunk)

                if reader.read(1):
                    raise RenderError("Source grew during snapshot copy.")

                writer.flush()

        _check_cancelled(cancel_event)

        if (
            hash_file(
                target,
                cancel_event=cancel_event,
            )
            != expected_hash
        ):
            raise RenderError("Snapshot content differs from source identity.")

        if (
            hash_file(
                source,
                cancel_event=cancel_event,
            )
            != expected_hash
        ):
            raise RenderError("Source changed during snapshot creation.")

        _check_cancelled(cancel_event)

        success = True

    except OSError as exc:
        raise RenderError(f"Cannot copy render asset snapshot: {source}") from exc

    finally:
        if owned and not success:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                # The enclosing job workspace owns this file.
                # Workspace cleanup can attempt removal later.
                pass


class LocalRenderWorkspace:
    """Own isolated transient files and persistent shot outputs."""

    def __init__(
        self,
        job_root: Path,
    ) -> None:
        _require_directory(job_root)

        self._root = job_root
        self._artifacts = job_root / "artifacts"
        self._workspace = job_root / "workspace"
        self._inputs = self._workspace / "inputs"

        self._cleaned = False

        for path in (
            self._artifacts,
            self._workspace,
        ):
            if _inspect(path) is not None:
                raise RenderError(f"Job workspace already initialized: {path}")

        _create_directory(self._artifacts)
        _create_directory(self._workspace)
        _create_directory(self._inputs)

    @property
    def video_path(self) -> Path:
        return self._workspace / "video.mp4"

    @property
    def audio_path(self) -> Path:
        return self._workspace / "audio.mp4"

    def artifact_path(
        self,
        index: int,
    ) -> Path:
        _require_directory(self._artifacts)

        return self._artifacts / f"{_shot_filename(index)}.mkv"

    def snapshot(
        self,
        shot: ValidatedShot,
        *,
        index: int,
        cancel_event: Event | None = None,
    ) -> ValidatedShot:
        _check_cancelled(cancel_event)

        if self._cleaned:
            raise RenderError("Render workspace is already closed.")

        if not isinstance(shot, ValidatedShot):
            raise RenderError("Expected a validated shot.")

        _require_directory(self._inputs)

        name = _shot_filename(index)
        suffix = shot.image_path.suffix.lower()

        if suffix not in (".png", ".jpg", ".jpeg"):
            raise RenderError("Unsupported snapshot image format.")

        if (shot.audio_path is None) != (shot.shot.audio_path is None):
            raise RenderError("Snapshot audio presence does not match shot.")

        if shot.audio_path is not None and shot.audio_path.suffix.lower() != ".wav":
            raise RenderError("Unsupported snapshot audio format.")

        image = self._inputs / f"{name}{suffix}"

        audio: Path | None = None

        if shot.audio_path is not None:
            audio = self._inputs / f"{name}.wav"

        for target in (image, audio):
            if target is not None and _inspect(target) is not None:
                raise RenderError(f"Snapshot destination already exists: {target}")

        _copy_snapshot(
            shot.image_path,
            image,
            cancel_event=cancel_event,
        )

        if shot.audio_path is not None and audio is not None:
            _copy_snapshot(
                shot.audio_path,
                audio,
                cancel_event=cancel_event,
            )

        return ValidatedShot(
            shot=shot.shot,
            image_path=image,
            audio_path=audio,
        )

    def cleanup(self) -> None:
        """Remove transient workspace files, preserving artifacts."""

        if self._cleaned:
            return

        _require_directory(self._root)

        if _inspect(self._workspace) is None:
            self._cleaned = True
            return

        _require_directory(self._workspace)

        def inspect_tree(directory: Path) -> None:
            _require_directory(directory)

            for child in directory.iterdir():
                metadata = _inspect(child)

                if metadata is None:
                    raise RenderError("Workspace changed during cleanup inspection.")

                if stat.S_ISDIR(metadata.st_mode):
                    inspect_tree(child)

                elif not stat.S_ISREG(metadata.st_mode):
                    raise UnsafePathError(f"Unexpected workspace file type: {child}")

        try:
            inspect_tree(self._workspace)
            shutil.rmtree(self._workspace)

        except OSError as exc:
            raise RenderError("Cannot clean transient render workspace.") from exc

        self._cleaned = True


class LocalRenderWorkspaceFactory:
    """Create workspaces under an authorized persistent jobs root."""

    def __init__(
        self,
        jobs_root: Path,
    ) -> None:
        _require_directory(jobs_root)
        self._jobs_root = jobs_root

    def create(
        self,
        job_id: str,
    ) -> LocalRenderWorkspace:
        safe_id = validate_job_id(job_id)

        _require_directory(self._jobs_root)

        job_root = self._jobs_root / safe_id

        _require_directory(job_root)

        manifest = _inspect(job_root / "manifest.json")

        if manifest is None or not stat.S_ISREG(manifest.st_mode):
            raise RenderError("Persistent job manifest must exist before workspace creation.")

        return LocalRenderWorkspace(job_root)
