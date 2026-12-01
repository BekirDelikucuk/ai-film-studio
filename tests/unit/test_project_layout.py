"""Tests for safe local project directory initialization."""

import os
import subprocess
from pathlib import Path

import pytest

from ai_film_studio.config import ApplicationSettings
from ai_film_studio.domain.errors import (
    AssetValidationError,
    UnsafePathError,
)
from ai_film_studio.infrastructure.project_layout import (
    LocalProjectLayout,
)


@pytest.fixture
def settings(tmp_path):
    root = tmp_path.resolve() / "project"
    root.mkdir()

    (root / "assets").mkdir()

    return ApplicationSettings(project_root=root)


@pytest.fixture
def initializer():
    return LocalProjectLayout()


def test_render_initialization_creates_required_directories(settings, initializer):
    layout = initializer.prepare(
        settings,
        initialize=True,
    )

    assert layout.project_root == settings.project_root
    assert layout.asset_root.is_dir()
    assert layout.output_root.is_dir()
    assert layout.cache_root.is_dir()
    assert layout.jobs_root.is_dir()

    assert not (layout.cache_root / "artifacts").exists()


def test_initialization_is_idempotent(settings, initializer):
    first = initializer.prepare(
        settings,
        initialize=True,
    )

    second = initializer.prepare(
        settings,
        initialize=True,
    )

    assert first == second


def test_readonly_layout_does_not_create_cache(settings, initializer):
    settings.output_root.mkdir()

    layout = initializer.prepare(
        settings,
        initialize=False,
    )

    assert layout.output_root.is_dir()
    assert not layout.cache_root.exists()
    assert not layout.jobs_root.exists()


def test_readonly_missing_output_rejected_without_writes(settings, initializer):
    with pytest.raises(AssetValidationError):
        initializer.prepare(
            settings,
            initialize=False,
        )

    assert not settings.output_root.exists()
    assert not settings.cache_root.exists()


def test_missing_project_root_not_created(tmp_path, initializer):
    settings = ApplicationSettings(project_root=(tmp_path.resolve() / "missing"))

    with pytest.raises(AssetValidationError):
        initializer.prepare(
            settings,
            initialize=True,
        )

    assert not settings.project_root.exists()


def test_missing_assets_not_created(settings, initializer):
    settings.asset_root.rmdir()

    with pytest.raises(AssetValidationError):
        initializer.prepare(
            settings,
            initialize=True,
        )

    assert not settings.asset_root.exists()
    assert not settings.output_root.exists()
    assert not settings.cache_root.exists()


@pytest.mark.parametrize(
    "root_name",
    ["asset_root", "output_root", "cache_root", "jobs_root"],
)
def test_file_in_directory_location_rejected(settings, initializer, root_name):
    target = getattr(settings, root_name)

    if target.is_dir():
        target.rmdir()

    target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    target.write_bytes(b"protected-existing-file")

    with pytest.raises(UnsafePathError):
        initializer.prepare(
            settings,
            initialize=True,
        )

    assert target.read_bytes() == (b"protected-existing-file")


def test_late_layout_conflict_prevents_earlier_writes(settings, initializer):
    settings.cache_root.mkdir()

    settings.jobs_root.write_bytes(b"protected")

    with pytest.raises(UnsafePathError):
        initializer.prepare(
            settings,
            initialize=True,
        )

    assert not settings.output_root.exists()

    assert settings.jobs_root.read_bytes() == (b"protected")


def test_existing_output_preserved(settings, initializer):
    settings.output_root.mkdir()

    existing = settings.output_root / "film.mp4"

    existing.write_bytes(b"previous-production-output")

    initializer.prepare(
        settings,
        initialize=True,
    )

    assert existing.read_bytes() == (b"previous-production-output")


def test_custom_layout(tmp_path, initializer):
    root = tmp_path.resolve()

    (root / "source").mkdir()

    settings = ApplicationSettings(
        project_root=root,
        asset_directory="source",
        output_directory="delivery",
        cache_directory="local-cache",
    )

    layout = initializer.prepare(
        settings,
        initialize=True,
    )

    assert layout.asset_root == root / "source"
    assert layout.output_root == root / "delivery"
    assert layout.cache_root == root / "local-cache"

    assert layout.jobs_root == (root / "local-cache" / "jobs")

    assert not (root / "assets").exists()
    assert not (root / "output").exists()
    assert not (root / ".cache").exists()


@pytest.mark.parametrize(
    "root_name",
    ["asset_root", "output_root", "cache_root", "jobs_root"],
)
def test_directory_symlink_rejected(
    settings,
    initializer,
    tmp_path,
    root_name,
):
    outside = tmp_path.resolve() / "outside"
    outside.mkdir()

    protected = outside / "protected.txt"
    protected.write_bytes(b"protected")

    target = getattr(
        settings,
        root_name,
    )

    if target.is_dir():
        target.rmdir()

    target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    target.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        initializer.prepare(
            settings,
            initialize=True,
        )

    assert protected.read_bytes() == b"protected"
    assert list(outside.iterdir()) == [protected]


def test_project_root_symlink_rejected(
    settings,
    initializer,
    tmp_path,
):
    alias = tmp_path.resolve() / "alias"

    alias.symlink_to(
        settings.project_root,
        target_is_directory=True,
    )

    invalid = ApplicationSettings(
        project_root=alias,
    )

    with pytest.raises(UnsafePathError):
        initializer.prepare(
            invalid,
            initialize=True,
        )


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_cache_junction_rejected(
    settings,
    initializer,
    tmp_path,
):
    outside = tmp_path.resolve() / "outside"
    outside.mkdir()

    protected = outside / "protected.txt"
    protected.write_bytes(b"protected")

    result = subprocess.run(
        [
            "cmd.exe",
            "/c",
            "mklink",
            "/J",
            str(settings.cache_root),
            str(outside),
        ],
        capture_output=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 0

    try:
        with pytest.raises(UnsafePathError):
            initializer.prepare(
                settings,
                initialize=True,
            )

        assert not settings.output_root.exists()
        assert protected.read_bytes() == b"protected"
        assert list(outside.iterdir()) == [protected]

    finally:
        os.rmdir(settings.cache_root)


def test_directory_creation_failure_reported(
    settings,
    initializer,
    monkeypatch,
):
    original = Path.mkdir

    def mkdir(path, *args, **kwargs):
        if path == settings.output_root:
            raise PermissionError("Synthetic permission denial.")

        return original(
            path,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        Path,
        "mkdir",
        mkdir,
    )

    with pytest.raises(
        AssetValidationError,
        match="Cannot create project directory",
    ):
        initializer.prepare(
            settings,
            initialize=True,
        )

    assert not settings.cache_root.exists()


def test_invalid_initialize_flag_rejected(
    settings,
    initializer,
):
    with pytest.raises(ValueError):
        initializer.prepare(
            settings,
            initialize=1,
        )

    assert not settings.output_root.exists()
