"""Filesystem security tests for protected output publication."""

import os
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import UnsafePathError
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)


@pytest.fixture
def publisher():
    return AtomicOutputPublisher()


def create_symlink(link, target, *, directory=False):

    try:
        link.symlink_to(
            target,
            target_is_directory=directory,
        )

    except OSError as exc:
        if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows symbolic link privilege unavailable.")

        raise


@pytest.mark.parametrize("overwrite", [False, True])
def test_symlink_destination_rejected(publisher, tmp_path, overwrite):

    root = tmp_path.resolve()

    source = root / "staged.mp4"
    protected = root / "protected.mp4"
    target = root / "final.mp4"

    source.write_bytes(b"new")
    protected.write_bytes(b"protected")

    create_symlink(target, protected)

    with pytest.raises(UnsafePathError):
        publisher.publish(
            source,
            target,
            overwrite=overwrite,
        )

    assert target.is_symlink()
    assert protected.read_bytes() == b"protected"
    assert source.read_bytes() == b"new"


def test_dangling_symlink_destination(publisher, tmp_path):

    root = tmp_path.resolve()

    missing = root / "missing.mp4"
    target = root / "final.mp4"

    create_symlink(target, missing)

    with pytest.raises(UnsafePathError):
        publisher.prepare(
            target,
            overwrite=True,
        )

    assert target.is_symlink()
    assert not missing.exists()


def test_symlink_source_rejected(publisher, tmp_path):

    root = tmp_path.resolve()

    original = root / "original.mp4"
    source = root / "staged.mp4"
    target = root / "final.mp4"

    original.write_bytes(b"original")
    target.write_bytes(b"protected")

    create_symlink(source, original)

    with pytest.raises(UnsafePathError):
        publisher.publish(
            source,
            target,
            overwrite=True,
        )

    assert original.read_bytes() == b"original"
    assert target.read_bytes() == b"protected"


def test_symlink_parent_rejected(publisher, tmp_path):

    root = tmp_path.resolve()

    external = root / "external"
    external.mkdir()

    redirected = root / "redirected"

    create_symlink(
        redirected,
        external,
        directory=True,
    )

    with pytest.raises(UnsafePathError):
        publisher.prepare(
            redirected / "final.mp4",
            overwrite=True,
        )

    assert not list(external.iterdir())


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_windows_junction_parent_rejected(publisher, tmp_path):

    root = tmp_path.resolve()

    external = root / "external"
    external.mkdir()

    junction = root / "junction"

    source = root / "staged.mp4"
    source.write_bytes(b"new")

    protected = external / "final.mp4"
    protected.write_bytes(b"protected")

    command = os.environ.get(
        "ComSpec",
        r"C:\Windows\System32\cmd.exe",
    )

    result = subprocess.run(
        [
            command,
            "/d",
            "/c",
            "mklink",
            "/J",
            str(junction),
            str(external),
        ],
        capture_output=True,
        text=False,
        check=False,
        timeout=30,
    )

    assert result.returncode == 0, (result.stdout + result.stderr).decode("utf-8", errors="replace")

    try:
        with pytest.raises(UnsafePathError):
            publisher.prepare(
                junction / "final.mp4",
                overwrite=True,
            )

        with pytest.raises(UnsafePathError):
            publisher.publish(
                source,
                junction / "final.mp4",
                overwrite=True,
            )

        assert protected.read_bytes() == b"protected"
        assert source.read_bytes() == b"new"

    finally:
        os.rmdir(junction)

    assert protected.read_bytes() == b"protected"


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [
        (stat.S_IFLNK, 0),
        (
            stat.S_IFREG,
            stat.FILE_ATTRIBUTE_REPARSE_POINT,
        ),
        (
            stat.S_IFDIR,
            stat.FILE_ATTRIBUTE_REPARSE_POINT,
        ),
    ],
)
def test_detectable_unsafe_component(publisher, mode, attributes):

    path = Mock(spec=Path)

    path.lstat.return_value = SimpleNamespace(
        st_mode=mode,
        st_file_attributes=attributes,
    )

    with pytest.raises(UnsafePathError):
        publisher._inspect_component(path)


def test_component_inspection_failure(publisher):

    path = Mock(spec=Path)

    path.lstat.side_effect = PermissionError("Access denied.")

    with pytest.raises(UnsafePathError):
        publisher._inspect_component(path)


def test_regular_file_inspection_failure(publisher):

    path = Mock(spec=Path)

    path.lstat.side_effect = PermissionError("Access denied.")

    with pytest.raises(UnsafePathError):
        publisher._regular_file_exists(path)


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [
        (stat.S_IFDIR, 0),
        (stat.S_IFLNK, 0),
        (stat.S_IFIFO, 0),
        (
            stat.S_IFREG,
            stat.FILE_ATTRIBUTE_REPARSE_POINT,
        ),
    ],
)
def test_nonregular_publication_file(publisher, mode, attributes):

    path = Mock(spec=Path)

    path.lstat.return_value = SimpleNamespace(
        st_mode=mode,
        st_file_attributes=attributes,
    )

    with pytest.raises(UnsafePathError):
        publisher._regular_file_exists(path)


def test_different_filesystem_rejected(publisher, tmp_path, monkeypatch):
    root = tmp_path.resolve()

    source = root / "staged.mp4"
    target = root / "final.mp4"

    source.write_bytes(b"new")
    target.write_bytes(b"protected")

    original_stat = Path.stat

    def fake_stat(path, *args, **kwargs):

        result = original_stat(
            path,
            *args,
            **kwargs,
        )

        # Preserve genuine lstat metadata.
        # Simulate another device only for the parent stat.
        if path == root and kwargs.get("follow_symlinks", True):
            return SimpleNamespace(
                st_mode=result.st_mode,
                st_dev=result.st_dev + 1,
                st_ino=result.st_ino,
                st_size=result.st_size,
                st_file_attributes=getattr(
                    result,
                    "st_file_attributes",
                    0,
                ),
            )

        return result

    monkeypatch.setattr(
        Path,
        "stat",
        fake_stat,
    )

    with pytest.raises(
        UnsafePathError,
        match="same filesystem",
    ):
        publisher.publish(
            source,
            target,
            overwrite=True,
        )

    assert target.read_bytes() == b"protected"
    assert source.read_bytes() == b"new"
