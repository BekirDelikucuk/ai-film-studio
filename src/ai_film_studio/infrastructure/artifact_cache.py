"""Protected local storage for verified content-addressed artifacts."""

import json
import os
import re
import stat
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any, Literal
from uuid import uuid4

from pydantic import ValidationError

from ai_film_studio.application.ports import CachedMediaValidator
from ai_film_studio.domain.cache_artifact import CachedArtifactMetadata
from ai_film_studio.domain.errors import (
    CacheError,
    ProcessCancelledError,
    UnsafePathError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.domain.render_job import RenderArtifact
from ai_film_studio.infrastructure.cache_keys import hash_file

CACHE_SCHEMA_VERSION: Literal["1.0"] = "1.0"
COPY_CHUNK_BYTES = 1024 * 1024
MAX_METADATA_BYTES = 64 * 1024

_KEY_PATTERN = re.compile(r"[0-9a-f]{64}")
_INVALID_CHARS = frozenset('<>:"|?*')


class _InvalidCacheEntry(CacheError):
    """A definitively invalid cache record."""


class LocalArtifactCache:
    """Store and retrieve immutable verified local artifacts.

    The cache root and source files must be authorized by
    the application. Sequential local jobs are assumed.
    """

    def __init__(
        self,
        root: Path,
        validator: CachedMediaValidator,
    ) -> None:

        self._validate_lexical_path(root)

        self._root = root
        self._validator = validator

        self._ensure_directory(
            self._root,
            create=True,
        )

        self._artifacts = self._root / "artifacts"
        self._quarantine = self._root / "quarantine"

        self._ensure_directory(
            self._artifacts,
            create=True,
        )

        self._ensure_directory(
            self._quarantine,
            create=True,
        )

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Artifact cache operation cancelled.")

    @staticmethod
    def _validate_lexical_path(path: Path) -> None:

        if not isinstance(path, Path) or not path.is_absolute() or path.drive.startswith("\\\\"):
            raise UnsafePathError("Expected an absolute local cache path.")

        for component in path.parts[1:]:
            if (
                component in (".", "..")
                or not component.strip()
                or component.endswith((" ", "."))
                or any(ord(char) < 32 or ord(char) == 127 for char in component)
                or any(char in _INVALID_CHARS for char in component)
                or PureWindowsPath(component).is_reserved()
            ):
                raise UnsafePathError(f"Unsafe cache path component: {component}")

    @staticmethod
    def _inspect(
        path: Path,
    ) -> os.stat_result | None:

        try:
            metadata = path.lstat()

        except FileNotFoundError:
            return None

        except OSError as exc:
            raise CacheError(f"Cannot inspect cache path: {path}") from exc

        if (
            stat.S_ISLNK(metadata.st_mode)
            or getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise UnsafePathError(f"Unsafe symbolic link or reparse point: {path}")

        return metadata

    def _ensure_directory(
        self,
        path: Path,
        *,
        create: bool,
    ) -> bool:

        self._validate_lexical_path(path)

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
                    raise CacheError(f"Cannot create cache directory: {component}") from exc

                metadata = self._inspect(component)

            if metadata is None or not stat.S_ISDIR(metadata.st_mode):
                raise UnsafePathError(f"Expected a safe directory: {component}")

        return True

    def _file_metadata(
        self,
        path: Path,
    ) -> os.stat_result | None:

        self._validate_lexical_path(path)

        if not self._ensure_directory(
            path.parent,
            create=False,
        ):
            return None

        metadata = self._inspect(path)

        if metadata is not None and not stat.S_ISREG(metadata.st_mode):
            raise UnsafePathError(f"Expected a regular cache file: {path}")

        return metadata

    @staticmethod
    def _validate_request(
        cache_key: str,
        shot_id: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
    ) -> None:

        if not isinstance(cache_key, str) or _KEY_PATTERN.fullmatch(cache_key) is None:
            raise CacheError("Expected lowercase SHA-256 cache key.")

        if type(expected_frames) is not int or expected_frames <= 0:
            raise CacheError("Expected a positive integer frame count.")

        if expected_frames * 2000 * 4 > ((2**32 - 1) - 4096):
            raise CacheError("Frame budget exceeds supported PCM size.")

        for value in (
            shot_id,
            renderer_version,
            ffmpeg_version,
        ):
            if not isinstance(value, str) or not value.strip():
                raise CacheError("Cache request identities must not be blank.")

        if not isinstance(profile, OutputProfile):
            raise CacheError("Expected an OutputProfile model.")

        OutputProfile.model_validate(profile.model_dump())

    def _entry_path(
        self,
        cache_key: str,
    ) -> Path:

        return self._artifacts / cache_key[:2] / cache_key

    @staticmethod
    def _unique_json_object(
        pairs: list[tuple[str, Any]],
    ) -> dict[str, Any]:

        result: dict[str, Any] = {}

        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")

            result[key] = value

        return result

    @staticmethod
    def _reject_json_constant(
        value: str,
    ) -> None:

        raise ValueError(f"Unsupported JSON constant: {value}")

    def _read_metadata(
        self,
        path: Path,
    ) -> CachedArtifactMetadata:

        metadata = self._file_metadata(path)

        if metadata is None:
            raise _InvalidCacheEntry("Cache metadata is missing.")

        if not 0 < metadata.st_size <= MAX_METADATA_BYTES:
            raise _InvalidCacheEntry("Invalid cache metadata size.")

        try:
            with path.open("rb") as stream:
                content = stream.read(MAX_METADATA_BYTES + 1)

        except OSError as exc:
            raise CacheError("Cannot read cache metadata.") from exc

        if len(content) != metadata.st_size:
            raise CacheError("Cache metadata changed during reading.")

        try:
            payload = json.loads(
                content.decode("utf-8"),
                object_pairs_hook=self._unique_json_object,
                parse_constant=self._reject_json_constant,
            )

            return CachedArtifactMetadata.model_validate(payload)

        except (
            UnicodeError,
            ValueError,
            RecursionError,
            ValidationError,
        ) as exc:
            raise _InvalidCacheEntry("Invalid cache metadata document.") from exc

    @staticmethod
    def _to_render_artifact(
        metadata: CachedArtifactMetadata,
        path: Path,
        shot_id: str,
    ) -> RenderArtifact:

        return RenderArtifact(
            shot_id=shot_id,
            cache_key=metadata.cache_key,
            file_path=str(path),
            file_hash=metadata.file_hash,
            frame_count=metadata.frame_count,
            duration_seconds=metadata.duration_seconds,
            file_size_bytes=metadata.file_size_bytes,
            renderer_version=metadata.renderer_version,
            ffmpeg_version=metadata.ffmpeg_version,
            created_at=metadata.created_at,
        )

    def _quarantine_entry(
        self,
        entry: Path,
        cache_key: str,
        cancel_event: Event | None,
    ) -> None:

        self._check_cancelled(cancel_event)

        if not self._ensure_directory(
            entry,
            create=False,
        ):
            return

        self._ensure_directory(
            self._quarantine,
            create=True,
        )

        # Reject unsafe child paths before relocating the entry.
        try:
            for child in entry.iterdir():
                metadata = self._inspect(child)

                if metadata is None or not stat.S_ISREG(metadata.st_mode):
                    raise UnsafePathError("Unsafe cache entry cannot be quarantined.")
        except OSError as exc:
            raise CacheError("Cannot inspect invalid cache entry.") from exc

        target = self._quarantine / f"{cache_key}-{uuid4().hex}"

        if self._inspect(target) is not None:
            raise CacheError("Quarantine destination already exists.")

        self._check_cancelled(cancel_event)

        try:
            os.rename(entry, target)

        except OSError as exc:
            raise CacheError("Cannot quarantine invalid cache entry.") from exc

    def lookup(
        self,
        cache_key: str,
        *,
        shot_id: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        cancel_event: Event | None = None,
    ) -> RenderArtifact | None:

        self._check_cancelled(cancel_event)

        self._validate_request(
            cache_key,
            shot_id,
            expected_frames,
            profile,
            renderer_version,
            ffmpeg_version,
        )

        entry = self._entry_path(cache_key)

        if not self._ensure_directory(
            entry,
            create=False,
        ):
            return None

        artifact = entry / "artifact.mkv"

        try:
            metadata = self._read_metadata(entry / "metadata.json")

            if (
                metadata.cache_key != cache_key
                or metadata.frame_count != expected_frames
                or metadata.renderer_version != renderer_version
                or metadata.ffmpeg_version != ffmpeg_version
            ):
                raise _InvalidCacheEntry("Cache metadata identity mismatch.")

            physical = self._file_metadata(artifact)

            if physical is None or physical.st_size != metadata.file_size_bytes:
                raise _InvalidCacheEntry("Cache artifact size mismatch.")

            actual_hash = hash_file(
                artifact,
                cancel_event=cancel_event,
            )

            if actual_hash != metadata.file_hash:
                raise _InvalidCacheEntry("Cache artifact SHA-256 mismatch.")

        except _InvalidCacheEntry:
            self._quarantine_entry(
                entry,
                cache_key,
                cancel_event,
            )

            return None

        self._validator.validate_cached(
            artifact,
            expected_frames=expected_frames,
            profile=profile,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

        # Verify the file still matches the validated identity.
        if (
            hash_file(
                artifact,
                cancel_event=cancel_event,
            )
            != metadata.file_hash
        ):
            raise CacheError("Cache artifact changed during media validation.")

        self._check_cancelled(cancel_event)

        return self._to_render_artifact(
            metadata,
            artifact,
            shot_id,
        )

    def _copy_source(
        self,
        source: Path,
        target: Path,
        cancel_event: Event | None,
    ) -> None:

        before = hash_file(
            source,
            cancel_event=cancel_event,
        )

        try:
            with (
                source.open("rb") as reader,
                target.open("xb") as writer,
            ):
                while True:
                    self._check_cancelled(cancel_event)

                    chunk = reader.read(COPY_CHUNK_BYTES)

                    if not chunk:
                        break

                    writer.write(chunk)

                writer.flush()
                os.fsync(writer.fileno())

        except OSError as exc:
            raise CacheError("Cannot stage cache artifact.") from exc

        if (
            hash_file(
                source,
                cancel_event=cancel_event,
            )
            != before
            or hash_file(
                target,
                cancel_event=cancel_event,
            )
            != before
        ):
            raise CacheError("Source artifact changed during staging.")

    @staticmethod
    def _write_metadata(
        path: Path,
        metadata: CachedArtifactMetadata,
    ) -> None:

        payload = (metadata.model_dump_json() + "\n").encode("utf-8")

        if len(payload) > MAX_METADATA_BYTES:
            raise CacheError("Cache metadata exceeds size limit.")

        try:
            with path.open("xb") as stream:
                stream.write(payload)

                stream.flush()
                os.fsync(stream.fileno())

        except OSError as exc:
            raise CacheError("Cannot write cache metadata.") from exc

    def store(
        self,
        source_path: Path,
        cache_key: str,
        *,
        shot_id: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        cancel_event: Event | None = None,
    ) -> RenderArtifact:

        self._check_cancelled(cancel_event)

        self._validate_request(
            cache_key,
            shot_id,
            expected_frames,
            profile,
            renderer_version,
            ffmpeg_version,
        )

        existing = self.lookup(
            cache_key,
            shot_id=shot_id,
            expected_frames=expected_frames,
            profile=profile,
            renderer_version=renderer_version,
            ffmpeg_version=ffmpeg_version,
            cancel_event=cancel_event,
        )

        if existing is not None:
            return existing

        if not isinstance(source_path, Path) or source_path.suffix.lower() != ".mkv":
            raise CacheError("Expected a local MKV source artifact.")

        source_metadata = self._file_metadata(source_path)

        if source_metadata is None or source_metadata.st_size <= 0:
            raise CacheError("Source artifact is missing or empty.")

        entry = self._entry_path(cache_key)

        self._ensure_directory(
            entry.parent,
            create=True,
        )

        result: RenderArtifact | None = None

        try:
            with TemporaryDirectory(
                prefix=".cache-stage-",
                dir=entry.parent,
            ) as directory:
                workspace = Path(directory)

                staged = workspace / "artifact.mkv"

                self._copy_source(
                    source_path,
                    staged,
                    cancel_event,
                )

                before = hash_file(
                    staged,
                    cancel_event=cancel_event,
                )

                self._validator.validate_cached(
                    staged,
                    expected_frames=expected_frames,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                if (
                    hash_file(
                        staged,
                        cancel_event=cancel_event,
                    )
                    != before
                ):
                    raise CacheError("Staged artifact changed during verification.")

                metadata = CachedArtifactMetadata(
                    schema_version=CACHE_SCHEMA_VERSION,
                    cache_key=cache_key,
                    file_hash=before,
                    frame_count=expected_frames,
                    file_size_bytes=staged.stat().st_size,
                    renderer_version=renderer_version,
                    ffmpeg_version=ffmpeg_version,
                    created_at=datetime.now(UTC),
                )

                self._write_metadata(
                    workspace / "metadata.json",
                    metadata,
                )

                result = self._to_render_artifact(
                    metadata,
                    entry / "artifact.mkv",
                    shot_id,
                )

                if not self._ensure_directory(entry.parent, create=False):
                    raise CacheError("Cache publication parent is missing.")

                if self._inspect(entry) is not None:
                    raise CacheError("Cache entry appeared before publication.")

                self._check_cancelled(cancel_event)

                # Publication commit point.
                os.rename(
                    workspace,
                    entry,
                )

        except OSError as exc:
            raise CacheError("Artifact cache publication failed.") from exc

        if result is None:
            raise CacheError("Cache publication produced no result.")

        return result
