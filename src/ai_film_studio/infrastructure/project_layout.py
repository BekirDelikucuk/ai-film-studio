"""Safe initialization of authorized local project directories."""

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from ai_film_studio.config import ApplicationSettings
from ai_film_studio.domain.errors import (
    AssetValidationError,
    UnsafePathError,
)


@dataclass(frozen=True, slots=True)
class ProjectLayout:
    """Verified physical directory layout."""

    project_root: Path
    asset_root: Path
    output_root: Path
    cache_root: Path
    jobs_root: Path


def _inspect_directory(
    path: Path,
) -> os.stat_result | None:
    try:
        metadata = path.lstat()

    except FileNotFoundError:
        return None

    except OSError as exc:
        raise AssetValidationError(f"Cannot inspect project directory: {path}") from exc

    if (
        stat.S_ISLNK(metadata.st_mode)
        or getattr(
            metadata,
            "st_file_attributes",
            0,
        )
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise UnsafePathError(f"Unsafe project directory link: {path}")

    if not stat.S_ISDIR(metadata.st_mode):
        raise UnsafePathError(f"Expected a directory, found another file type: {path}")

    return metadata


def _require_directory(path: Path) -> Path:
    for component in (
        *reversed(path.parents),
        path,
    ):
        if _inspect_directory(component) is None:
            raise AssetValidationError(f"Required project directory does not exist: {component}")

    try:
        resolved = path.resolve(strict=True)

    except (OSError, RuntimeError) as exc:
        raise AssetValidationError(f"Cannot resolve project directory: {path}") from exc

    if (
        not resolved.is_absolute()
        or resolved.drive.startswith("\\\\")
        or str(resolved).startswith(("\\\\", "//"))
    ):
        raise UnsafePathError(f"Expected a local project directory: {path}")

    return resolved


def _preflight_optional_directory(
    path: Path,
) -> None:
    for component in (
        *reversed(path.parents),
        path,
    ):
        metadata = _inspect_directory(component)

        if metadata is None:
            return


def _ensure_directory(path: Path) -> Path:
    _require_directory(path.parent)

    if _inspect_directory(path) is None:
        try:
            path.mkdir()

        except OSError as exc:
            raise AssetValidationError(f"Cannot create project directory: {path}") from exc

    return _require_directory(path)


def _require_contained(
    path: Path,
    root: Path,
) -> None:
    if path == root or not path.is_relative_to(root):
        raise UnsafePathError(f"Directory escapes authorized project root: {path}")


def _require_disjoint(
    paths: tuple[Path, ...],
) -> None:
    for index, first in enumerate(paths):
        for second in paths[index + 1 :]:
            if first.is_relative_to(second) or second.is_relative_to(first):
                raise UnsafePathError(f"Overlapping project directories: {first}, {second}")


class LocalProjectLayout:
    """Inspect or initialize a trusted local project layout."""

    def prepare(
        self,
        settings: ApplicationSettings,
        *,
        initialize: bool = False,
    ) -> ProjectLayout:
        settings = ApplicationSettings.model_validate(settings)

        if type(initialize) is not bool:
            raise ValueError("Initialize must be a boolean.")

        project = _require_directory(settings.project_root)

        assets = _require_directory(settings.asset_root)

        _require_contained(
            assets,
            project,
        )

        output = project / settings.output_directory

        cache = project / settings.cache_directory

        jobs = cache / "jobs"

        for directory in (
            output,
            cache,
            jobs,
        ):
            _require_contained(
                directory,
                project,
            )

            _preflight_optional_directory(directory)

        _require_disjoint((assets, output, cache))

        # Resolve existing roots before the first write.
        existing = [assets]

        for directory in (output, cache):
            if _inspect_directory(directory) is not None:
                resolved = _require_directory(directory)

                _require_contained(
                    resolved,
                    project,
                )

                existing.append(resolved)

        _require_disjoint(tuple(existing))

        if initialize:
            output = _ensure_directory(output)

            cache = _ensure_directory(cache)

            jobs = _ensure_directory(cache / "jobs")

        else:
            output = _require_directory(output)

            if _inspect_directory(cache) is not None:
                cache = _require_directory(cache)

                jobs = cache / "jobs"

                if _inspect_directory(jobs) is not None:
                    jobs = _require_directory(jobs)

        for directory in (
            assets,
            output,
            cache,
            jobs,
        ):
            _require_contained(
                directory,
                project,
            )

        _require_disjoint((assets, output, cache))

        _require_contained(
            jobs,
            cache,
        )

        return ProjectLayout(
            project_root=project,
            asset_root=assets,
            output_root=output,
            cache_root=cache,
            jobs_root=jobs,
        )
