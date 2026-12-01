"""Security boundary tests for render workspace ownership."""

import os
import subprocess

import pytest

from ai_film_studio.application.validator import ValidatedShot
from ai_film_studio.domain.errors import UnsafePathError
from ai_film_studio.domain.models import Shot
from ai_film_studio.infrastructure.render_workspace import (
    LocalRenderWorkspace,
    LocalRenderWorkspaceFactory,
)


@pytest.fixture
def env(tmp_path):
    root = tmp_path.resolve()

    job = root / "job-001"
    job.mkdir()

    outside = root / "outside"
    outside.mkdir()

    protected = outside / "protected.png"
    protected.write_bytes(b"protected-content")

    workspace = LocalRenderWorkspace(job)

    return {
        "root": root,
        "job": job,
        "outside": outside,
        "protected": protected,
        "workspace": workspace,
    }


def assert_protected(env):
    assert env["protected"].read_bytes() == (b"protected-content")


def test_relative_workspace_root_rejected():
    from pathlib import Path

    with pytest.raises(UnsafePathError):
        LocalRenderWorkspaceFactory(Path("relative/jobs"))


@pytest.mark.parametrize(
    "component",
    ["..", "NUL", "CON", "trailing.", "trailing ", "bad:name"],
)
def test_unsafe_workspace_root(tmp_path, component):
    with pytest.raises(UnsafePathError):
        LocalRenderWorkspaceFactory(tmp_path.resolve() / component)


def test_workspace_root_symlink(env):
    alias = env["root"] / "alias"

    alias.symlink_to(
        env["outside"],
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        LocalRenderWorkspace(alias)

    assert_protected(env)


def test_source_symlink_rejected(env):
    source = env["root"] / "source.png"
    source.symlink_to(env["protected"])

    shot = Shot(
        shot_id="shot-001",
        image_path="assets/source.png",
        duration_frames=24,
    )

    validated = ValidatedShot(
        shot=shot,
        image_path=source,
        audio_path=None,
    )

    with pytest.raises(UnsafePathError):
        env["workspace"].snapshot(
            validated,
            index=1,
        )

    assert_protected(env)


def test_artifact_directory_symlink_rejected(env):
    artifacts = env["job"] / "artifacts"
    artifacts.rmdir()

    artifacts.symlink_to(
        env["outside"],
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        env["workspace"].artifact_path(1)

    assert_protected(env)


def test_cleanup_rejects_file_symlink(env):
    alias = env["job"] / "workspace" / "external.png"

    alias.symlink_to(env["protected"])

    with pytest.raises(UnsafePathError):
        env["workspace"].cleanup()

    assert alias.is_symlink()
    assert_protected(env)


def test_cleanup_rejects_directory_symlink(env):
    alias = env["job"] / "workspace" / "external"

    alias.symlink_to(
        env["outside"],
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        env["workspace"].cleanup()

    assert_protected(env)


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_cleanup_rejects_windows_junction(env):
    junction = env["job"] / "workspace" / "junction"

    result = subprocess.run(
        [
            "cmd.exe",
            "/c",
            "mklink",
            "/J",
            str(junction),
            str(env["outside"]),
        ],
        capture_output=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 0

    try:
        with pytest.raises(UnsafePathError):
            env["workspace"].cleanup()

        assert_protected(env)

    finally:
        os.rmdir(junction)


def test_cleanup_rejects_replaced_workspace_root(env):
    workspace = env["job"] / "workspace"

    (workspace / "inputs").rmdir()
    workspace.rmdir()

    workspace.symlink_to(
        env["outside"],
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        env["workspace"].cleanup()

    assert_protected(env)
