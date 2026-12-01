"""Deterministic content-based identities for rendered artifacts."""

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from threading import Event

from pydantic import BaseModel, ConfigDict, field_validator

from ai_film_studio.domain.errors import (
    CacheError,
    DependencyError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
    Storyboard,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegExecutables
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import build_video_filter

CACHE_SCHEMA_VERSION = "1.0"
RENDERER_VERSION = "intermediate-renderer-1"
HASH_CHUNK_BYTES = 1024 * 1024

HASH_PATTERN = re.compile(r"[0-9a-f]{64}")

IMAGE_FORMATS = {
    ".png": "png_pipe",
    ".jpg": "jpeg_pipe",
    ".jpeg": "jpeg_pipe",
}


def _check_cancelled(
    cancel_event: Event | None,
) -> None:

    if cancel_event is not None and cancel_event.is_set():
        raise ProcessCancelledError("Cache identity calculation cancelled.")


def _nonblank(value: str) -> str:

    if not value.strip():
        raise ValueError("Identity value must not be blank.")

    return value


def _validate_digest(value: str) -> str:

    if HASH_PATTERN.fullmatch(value) is None:
        raise ValueError("Expected lowercase SHA-256 digest.")

    return value


class MediaToolIdentity(BaseModel):
    """Immutable identity of the configured media toolchain."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        revalidate_instances="always",
    )

    ffmpeg_version: str
    ffmpeg_sha256: str
    ffprobe_version: str
    ffprobe_sha256: str

    @field_validator("ffmpeg_version", "ffprobe_version")
    @classmethod
    def validate_version(cls, value: str) -> str:

        return _nonblank(value)

    @field_validator("ffmpeg_sha256", "ffprobe_sha256")
    @classmethod
    def validate_hash(cls, value: str) -> str:

        return _validate_digest(value)


def canonical_hash(payload: object) -> str:
    """Hash a JSON-compatible canonical payload."""

    try:
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

    except (TypeError, ValueError, UnicodeError) as exc:
        raise CacheError("Cannot serialize canonical cache identity.") from exc

    return hashlib.sha256(encoded).hexdigest()


def _reject_reparse_point(
    metadata: os.stat_result,
) -> None:

    if (
        stat.S_ISLNK(metadata.st_mode)
        or getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise CacheError("Symbolic links and reparse points are unsupported.")


def _validate_local_file(path: Path) -> os.stat_result:

    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path.drive.startswith("\\\\")
        or ".." in path.parts
    ):
        raise CacheError("Expected an authorized absolute local file path.")

    for parent in reversed(path.parents):
        metadata = parent.lstat()

        _reject_reparse_point(metadata)

        if not stat.S_ISDIR(metadata.st_mode):
            raise CacheError("Invalid file parent directory.")

    metadata = path.lstat()

    _reject_reparse_point(metadata)

    if not stat.S_ISREG(metadata.st_mode):
        raise CacheError("Expected a regular local file.")

    return metadata


def _file_signature(
    metadata: os.stat_result,
) -> tuple[int, int, int, int, int]:

    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def hash_file(
    path: Path,
    *,
    cancel_event: Event | None = None,
) -> str:
    """Hash authorized local file bytes with bounded reads."""

    _check_cancelled(cancel_event)

    digest = hashlib.sha256()

    try:
        before = _validate_local_file(path)
        signature = _file_signature(before)

        total_bytes = 0

        with path.open("rb") as stream:
            if _file_signature(os.fstat(stream.fileno())) != signature:
                raise CacheError("File changed before hashing.")

            while True:
                _check_cancelled(cancel_event)

                chunk = stream.read(HASH_CHUNK_BYTES)

                if not chunk:
                    break

                total_bytes += len(chunk)

                digest.update(chunk)

                if total_bytes > before.st_size:
                    raise CacheError("File grew during hashing.")

            after_open = os.fstat(stream.fileno())

            if total_bytes != before.st_size or _file_signature(after_open) != signature:
                raise CacheError("File changed during hashing.")

        after = _validate_local_file(path)

        if _file_signature(after) != signature:
            raise CacheError("File changed after hashing.")

    except (OSError, RuntimeError, ValueError) as exc:
        raise CacheError(f"Cannot hash local file: {path}") from exc

    _check_cancelled(cancel_event)

    return digest.hexdigest()


def inspect_tool_identity(
    tools: FFmpegExecutables,
    runner: ProcessRunner,
    *,
    cancel_event: Event | None = None,
) -> MediaToolIdentity:
    """Inspect configured executable identities once per session."""

    identities: dict[str, str] = {}

    for name, executable in (
        ("ffmpeg", tools.ffmpeg),
        ("ffprobe", tools.ffprobe),
    ):
        _check_cancelled(cancel_event)

        try:
            before = _file_signature(_validate_local_file(executable))

            digest = hash_file(
                executable,
                cancel_event=cancel_event,
            )

            if _file_signature(_validate_local_file(executable)) != before:
                raise DependencyError(f"{name} changed during hashing.")

            result = runner.run(
                executable,
                ["-version"],
                timeout=30.0,
                cancel_event=cancel_event,
            )

            after = _file_signature(_validate_local_file(executable))

        except (ProcessCancelledError, ProcessTimeoutError):
            raise

        except (
            CacheError,
            ProcessExecutionError,
            OSError,
            RuntimeError,
            ValueError,
        ) as exc:
            raise DependencyError(f"Cannot inspect {name} identity.") from exc

        if before != after:
            raise DependencyError(f"{name} changed during version inspection.")

        if result.returncode != 0:
            raise DependencyError(f"{name} version inspection failed.")

        lines = result.stdout.splitlines()

        if (
            not lines
            or not lines[0].startswith(f"{name} version ")
            or not lines[0][len(f"{name} version ") :].strip()
        ):
            raise DependencyError(f"Invalid {name} version response.")

        identities[f"{name}_version"] = lines[0].strip()
        identities[f"{name}_sha256"] = digest

    _check_cancelled(cancel_event)

    return MediaToolIdentity.model_validate(identities)


def storyboard_hash(storyboard: Storyboard) -> str:
    """Hash the complete normalized storyboard document."""

    if not isinstance(storyboard, Storyboard):
        raise CacheError("Expected a Storyboard model.")

    validated = Storyboard.model_validate(storyboard.model_dump())

    return canonical_hash(validated.model_dump(mode="json"))


def build_cache_key(
    shot: Shot,
    image_path: Path,
    audio_path: Path | None,
    *,
    profile: OutputProfile,
    tools: MediaToolIdentity,
    renderer_version: str = RENDERER_VERSION,
    cancel_event: Event | None = None,
) -> str:
    """Build the content identity of one complete rendered shot."""

    _check_cancelled(cancel_event)

    if not isinstance(shot, Shot):
        raise CacheError("Expected a Shot model.")

    if not isinstance(profile, OutputProfile):
        raise CacheError("Expected an OutputProfile model.")

    if not isinstance(tools, MediaToolIdentity):
        raise CacheError("Expected a MediaToolIdentity model.")

    shot = Shot.model_validate(shot.model_dump())

    profile = OutputProfile.model_validate(profile.model_dump())

    tools = MediaToolIdentity.model_validate(tools)

    if not isinstance(renderer_version, str) or not renderer_version.strip():
        raise CacheError("Renderer version must be a nonblank string.")

    if not isinstance(image_path, Path):
        raise CacheError("Expected a local image path.")

    image_format = IMAGE_FORMATS.get(image_path.suffix.lower())

    if image_format is None:
        raise CacheError("Unsupported image input format.")

    if shot.has_audio != (audio_path is not None):
        raise CacheError("Shot audio declaration and resolved audio disagree.")

    image_digest = hash_file(
        image_path,
        cancel_event=cancel_event,
    )

    audio_identity: dict[str, str]

    if audio_path is None:
        audio_identity = {
            "kind": "silence",
        }

    else:
        if not isinstance(audio_path, Path) or audio_path.suffix.lower() != ".wav":
            raise CacheError("Expected a local WAV audio path.")

        audio_identity = {
            "kind": "file",
            "sha256": hash_file(
                audio_path,
                cancel_event=cancel_event,
            ),
        }

    payload = {
        "schema_version": CACHE_SCHEMA_VERSION,
        "artifact_kind": "complete-shot-mkv",
        "image": {
            "format": image_format,
            "sha256": image_digest,
        },
        "audio": audio_identity,
        "frame_count": shot.frame_count,
        "camera_motion": shot.camera_motion.value,
        "video_filter": build_video_filter(shot, profile),
        "output_profile": profile.model_dump(mode="json"),
        "intermediate_profile": {
            "container": "matroska",
            "audio_codec": "pcm_s16le",
            "audio_sample_rate": 48000,
            "audio_channels": 2,
            "samples_per_video_frame": 2000,
        },
        "renderer_version": renderer_version,
        "media_tools": tools.model_dump(mode="json"),
    }

    _check_cancelled(cancel_event)

    return canonical_hash(payload)
