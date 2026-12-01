"""Bounded and strict loading of explicitly selected local storyboards."""

import json
import os
import stat
from pathlib import Path, PureWindowsPath
from typing import Never

from pydantic import ValidationError

from ai_film_studio.domain.errors import (
    StoryboardValidationError,
    UnsafePathError,
)
from ai_film_studio.domain.models import Storyboard

MAX_STORYBOARD_BYTES = 4 * 1024 * 1024


def _unique_object(
    pairs: list[tuple[str, object]],
) -> dict[str, object]:
    result: dict[str, object] = {}

    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key}")

        result[key] = value

    return result


def _reject_constant(value: str) -> Never:
    raise ValueError(f"Unsupported JSON constant: {value}")


def _inspect(path: Path) -> os.stat_result:
    try:
        metadata = path.lstat()

    except OSError as exc:
        raise StoryboardValidationError(f"Cannot access storyboard path: {path}") from exc

    if (
        stat.S_ISLNK(metadata.st_mode)
        or getattr(
            metadata,
            "st_file_attributes",
            0,
        )
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise UnsafePathError(f"Unsafe storyboard filesystem link: {path}")

    return metadata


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


def _validate_path_components(path: Path) -> None:
    """Reject ambiguous or unsafe local path components."""

    invalid_characters = frozenset('<>:"/\\|?*')

    for component in path.parts[1:]:
        if (
            not component.strip()
            or component in (".", "..")
            or component.endswith((" ", "."))
            or any(ord(char) < 32 or ord(char) == 127 for char in component)
            or any(char in invalid_characters for char in component)
            or PureWindowsPath(component).is_reserved()
        ):
            raise UnsafePathError("Unsafe storyboard path component.")


def _local_path(path: Path) -> Path:
    if not isinstance(path, Path):
        raise StoryboardValidationError("Storyboard path must be a Path instance.")

    if (
        path.drive.startswith("\\\\")
        or str(path).startswith(("\\\\", "//"))
        or ".." in path.parts
        or (path.drive and not path.is_absolute())
    ):
        raise UnsafePathError("Expected a local storyboard path without traversal.")

    candidate = path if path.is_absolute() else Path.cwd() / path

    if (
        not candidate.is_absolute()
        or candidate.drive.startswith("\\\\")
        or str(candidate).startswith(("\\\\", "//"))
    ):
        raise UnsafePathError("Storyboard path must refer to local storage.")

    _validate_path_components(candidate)

    if candidate.suffix.lower() != ".json":
        raise StoryboardValidationError("Storyboard file must use the .json extension.")

    return candidate


class LocalStoryboardLoader:
    """Load a local JSON document into the strict domain model."""

    def load(self, path: Path) -> Storyboard:
        candidate = _local_path(path)

        for parent in reversed(candidate.parents):
            metadata = _inspect(parent)

            if not stat.S_ISDIR(metadata.st_mode):
                raise UnsafePathError(f"Invalid storyboard parent directory: {parent}")

        metadata = _inspect(candidate)

        if not stat.S_ISREG(metadata.st_mode):
            raise UnsafePathError("Storyboard must be a regular file.")

        if not 0 < metadata.st_size <= MAX_STORYBOARD_BYTES:
            raise StoryboardValidationError("Storyboard file is empty or exceeds the 4 MiB limit.")

        expected = _signature(metadata)

        try:
            with candidate.open("rb") as stream:
                if _signature(os.fstat(stream.fileno())) != expected:
                    raise StoryboardValidationError("Storyboard changed before reading.")

                content = stream.read(MAX_STORYBOARD_BYTES + 1)

                if _signature(os.fstat(stream.fileno())) != expected:
                    raise StoryboardValidationError("Storyboard changed during reading.")

        except OSError as exc:
            raise StoryboardValidationError(f"Cannot read storyboard: {candidate}") from exc

        if (
            len(content) != metadata.st_size
            or len(content) > MAX_STORYBOARD_BYTES
            or _signature(_inspect(candidate)) != expected
        ):
            raise StoryboardValidationError("Storyboard identity changed during reading.")

        try:
            document = json.loads(
                content.decode("utf-8-sig"),
                object_pairs_hook=_unique_object,
                parse_constant=_reject_constant,
            )

            if not isinstance(document, dict):
                raise ValueError("Storyboard JSON root must be an object.")

            return Storyboard.model_validate(document)

        except (
            UnicodeError,
            ValidationError,
            ValueError,
            RecursionError,
        ) as exc:
            raise StoryboardValidationError(f"Invalid storyboard JSON: {exc}") from exc
