"""Filesystem security and failure tests for artifact storage."""

import os
import subprocess
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.errors import (
    CacheError,
    ProcessCancelledError,
    UnsafePathError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure import artifact_cache
from ai_film_studio.infrastructure.artifact_cache import (
    LocalArtifactCache,
)


@pytest.fixture
def environment(tmp_path):

    root = tmp_path.resolve()
    cache_root = root / "cache"
    source = root / "source.mkv"

    source.write_bytes(b"synthetic-cache-artifact" * 100)

    validator = Mock()

    cache = LocalArtifactCache(
        cache_root,
        validator,
    )

    key = "a" * 64

    return {
        "root": root,
        "cache_root": cache_root,
        "source": source,
        "cache": cache,
        "validator": validator,
        "key": key,
        "entry": cache_root / "artifacts" / "aa" / key,
        "parameters": {
            "shot_id": "shot-001",
            "expected_frames": 120,
            "profile": OutputProfile(),
            "renderer_version": "intermediate-renderer-1",
            "ffmpeg_version": "ffmpeg version test",
        },
    }


def store(env, **updates):

    return env["cache"].store(
        env["source"],
        env["key"],
        **{**env["parameters"], **updates},
    )


def lookup(env, **updates):

    return env["cache"].lookup(
        env["key"],
        **{**env["parameters"], **updates},
    )


def quarantined(env):

    return list((env["cache_root"] / "quarantine").iterdir())


def assert_no_staging(env):

    assert not list(env["cache_root"].rglob(".cache-stage-*"))


@pytest.mark.parametrize(
    "root",
    [Path("relative"), "cache", None],
)
def test_invalid_cache_root(root):

    with pytest.raises(UnsafePathError):
        LocalArtifactCache(root, Mock())


def test_traversal_cache_root(tmp_path):

    root = tmp_path.resolve() / ".." / "cache"

    with pytest.raises(UnsafePathError):
        LocalArtifactCache(root, Mock())


@pytest.mark.parametrize(
    "component",
    ["NUL", "CON", "trailing.", "trailing ", "bad:name"],
)
def test_unsafe_root_components(tmp_path, component):

    root = tmp_path.resolve() / component

    with pytest.raises(UnsafePathError):
        LocalArtifactCache(root, Mock())


def test_cache_root_is_file(tmp_path):

    root = tmp_path.resolve() / "cache"

    root.write_bytes(b"not-a-directory")

    with pytest.raises(UnsafePathError):
        LocalArtifactCache(root, Mock())


def test_cache_root_symbolic_link(tmp_path):

    root = tmp_path.resolve()

    outside = root / "outside"
    outside.mkdir()

    alias = root / "cache"
    alias.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        LocalArtifactCache(alias, Mock())

    assert list(outside.iterdir()) == []


def test_cache_parent_symbolic_link(tmp_path):

    root = tmp_path.resolve()

    outside = root / "outside"
    outside.mkdir()

    alias = root / "alias"
    alias.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        LocalArtifactCache(
            alias / "cache",
            Mock(),
        )

    assert list(outside.iterdir()) == []


def test_shard_symbolic_link(environment):

    env = environment

    outside = env["root"] / "outside"
    outside.mkdir()

    env["entry"].parent.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        lookup(env)

    with pytest.raises(UnsafePathError):
        store(env)

    assert list(outside.iterdir()) == []


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_shard_windows_junction(environment):

    env = environment

    outside = env["root"] / "outside"
    outside.mkdir()

    junction = env["entry"].parent

    result = subprocess.run(
        [
            "cmd.exe",
            "/c",
            "mklink",
            "/J",
            str(junction),
            str(outside),
        ],
        capture_output=True,
        check=False,
        timeout=15,
    )

    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")

    try:
        with pytest.raises(UnsafePathError):
            lookup(env)

        with pytest.raises(UnsafePathError):
            store(env)

        assert list(outside.iterdir()) == []

    finally:
        os.rmdir(junction)


@pytest.mark.parametrize(
    "filename",
    ["artifact.mkv", "metadata.json"],
)
def test_entry_file_symbolic_link(environment, filename):

    env = environment

    store(env)

    target = env["entry"] / filename

    original = target.read_bytes()

    outside = env["root"] / "protected.bin"
    outside.write_bytes(original)

    target.unlink()
    target.symlink_to(outside)

    env["validator"].reset_mock()

    with pytest.raises(UnsafePathError):
        lookup(env)

    assert outside.read_bytes() == original
    assert target.is_symlink()
    assert quarantined(env) == []

    env["validator"].validate_cached.assert_not_called()


@pytest.mark.parametrize(
    "filename",
    ["artifact.mkv", "metadata.json"],
)
def test_entry_file_replaced_by_directory(environment, filename):

    env = environment

    store(env)

    target = env["entry"] / filename

    target.unlink()
    target.mkdir()

    with pytest.raises(UnsafePathError):
        lookup(env)

    assert target.is_dir()
    assert quarantined(env) == []


def test_source_symbolic_link(environment):

    env = environment

    original = env["source"]

    link = env["root"] / "linked.mkv"
    link.symlink_to(original)

    env["source"] = link

    with pytest.raises(UnsafePathError):
        store(env)

    assert original.is_file()
    assert not env["entry"].exists()


def test_unsafe_quarantine_child(environment):

    env = environment

    store(env)

    outside = env["root"] / "protected.txt"
    outside.write_bytes(b"protected")

    alias = env["entry"] / "unexpected-link"

    alias.symlink_to(outside)

    (env["entry"] / "metadata.json").write_bytes(b"invalid-json")

    with pytest.raises(UnsafePathError):
        lookup(env)

    assert env["entry"].is_dir()
    assert alias.is_symlink()
    assert outside.read_bytes() == b"protected"
    assert quarantined(env) == []


def test_quarantine_root_symbolic_link(environment):

    env = environment

    stored = store(env)

    outside = env["root"] / "outside"
    outside.mkdir()

    quarantine = env["cache_root"] / "quarantine"

    quarantine.rmdir()

    quarantine.symlink_to(
        outside,
        target_is_directory=True,
    )

    Path(stored.file_path).write_bytes(b"corruption")

    with pytest.raises(UnsafePathError):
        lookup(env)

    assert env["entry"].is_dir()
    assert list(outside.iterdir()) == []


def test_quarantine_listing_failure(environment, monkeypatch):

    env = environment

    store(env)

    (env["entry"] / "metadata.json").write_bytes(b"invalid-json")

    original = Path.iterdir

    def iterdir(path):

        if path == env["entry"]:
            raise PermissionError("Synthetic listing denial.")

        return original(path)

    monkeypatch.setattr(Path, "iterdir", iterdir)

    with pytest.raises(
        CacheError,
        match="Cannot inspect invalid cache entry",
    ):
        lookup(env)

    assert env["entry"].is_dir()
    assert quarantined(env) == []


def test_metadata_read_failure(environment, monkeypatch):

    env = environment

    store(env)

    metadata = env["entry"] / "metadata.json"

    original = Path.open

    def open_file(path, *args, **kwargs):

        if path == metadata:
            raise PermissionError("Synthetic read denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)

    with pytest.raises(
        CacheError,
        match="Cannot read cache metadata",
    ):
        lookup(env)

    assert env["entry"].is_dir()
    assert quarantined(env) == []


def test_metadata_write_failure(environment, monkeypatch):

    env = environment

    original = Path.open

    def open_file(path, *args, **kwargs):

        if path.name == "metadata.json":
            raise PermissionError("Synthetic write denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)

    with pytest.raises(
        CacheError,
        match="Cannot write cache metadata",
    ):
        store(env)

    assert not env["entry"].exists()
    assert_no_staging(env)


def test_directory_creation_failure(tmp_path, monkeypatch):

    root = tmp_path.resolve() / "cache"

    original = Path.mkdir

    def mkdir(path, *args, **kwargs):

        if path == root:
            raise PermissionError("Synthetic mkdir denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir)

    with pytest.raises(CacheError):
        LocalArtifactCache(root, Mock())

    assert not root.exists()


def test_file_inspection_failure(environment, monkeypatch):

    env = environment

    original = Path.lstat

    def lstat(path):

        if path == env["entry"].parent:
            raise PermissionError("Synthetic lstat denial.")

        return original(path)

    monkeypatch.setattr(Path, "lstat", lstat)

    with pytest.raises(CacheError):
        lookup(env)

    env["validator"].validate_cached.assert_not_called()


def test_invalid_profile_instance(environment):

    invalid = OutputProfile().model_copy(update={"crf": 100})

    with pytest.raises(ValidationError):
        lookup(
            environment,
            profile=invalid,
        )


def test_source_changed_during_copy(environment, monkeypatch):

    env = environment

    original = artifact_cache.hash_file
    changed = False

    def hash_file(path, **kwargs):

        nonlocal changed

        digest = original(path, **kwargs)

        if path == env["source"] and not changed:
            changed = True

            with path.open("ab") as stream:
                stream.write(b"source-change")

        return digest

    monkeypatch.setattr(
        artifact_cache,
        "hash_file",
        hash_file,
    )

    with pytest.raises(
        CacheError,
        match="Source artifact changed",
    ):
        store(env)

    assert not env["entry"].exists()
    assert_no_staging(env)

    env["validator"].validate_cached.assert_not_called()


def test_staging_copy_write_failure(environment, monkeypatch):

    env = environment

    original = Path.open

    def open_file(path, *args, **kwargs):

        if path.name == "artifact.mkv" and args and args[0] == "xb":
            raise PermissionError("Synthetic staging write denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)

    with pytest.raises(
        CacheError,
        match="Cannot stage cache artifact",
    ):
        store(env)

    assert not env["entry"].exists()
    assert_no_staging(env)


def test_media_fsync_failure(environment, monkeypatch):

    env = environment

    def fsync(fd):

        raise OSError("Synthetic flush failure.")

    monkeypatch.setattr(os, "fsync", fsync)

    with pytest.raises(CacheError):
        store(env)

    assert not env["entry"].exists()
    assert_no_staging(env)


def test_missing_publication_parent_rejected(environment, monkeypatch):

    env = environment
    cache = env["cache"]

    original = cache._ensure_directory

    validated = False

    def verify(*args, **kwargs):

        nonlocal validated

        validated = True

    env["validator"].validate_cached.side_effect = verify

    def ensure(path, *, create):

        if validated and path == env["entry"].parent and not create:
            return False

        return original(path, create=create)

    monkeypatch.setattr(
        cache,
        "_ensure_directory",
        ensure,
    )

    with pytest.raises(
        CacheError,
        match="Cache publication parent is missing",
    ):
        store(env)

    assert not env["entry"].exists()
    assert_no_staging(env)


def test_existing_competing_entry_not_replaced(environment):

    env = environment

    def verify(*args, **kwargs):

        env["entry"].mkdir()

        (env["entry"] / "protected.bin").write_bytes(b"existing-entry")

    env["validator"].validate_cached.side_effect = verify

    with pytest.raises(
        CacheError,
        match="Cache entry appeared",
    ):
        store(env)

    assert (env["entry"] / "protected.bin").read_bytes() == b"existing-entry"

    assert_no_staging(env)


def test_cancel_before_publication(environment, monkeypatch):

    env = environment
    cache = env["cache"]

    event = Event()

    original = cache._write_metadata

    def write_metadata(path, metadata):

        original(path, metadata)

        event.set()

    monkeypatch.setattr(
        cache,
        "_write_metadata",
        write_metadata,
    )

    with pytest.raises(ProcessCancelledError):
        store(
            env,
            cancel_event=event,
        )

    assert not env["entry"].exists()
    assert_no_staging(env)


def test_commit_point_does_not_report_cancellation(environment, monkeypatch):

    env = environment

    event = Event()
    original = os.rename

    def rename(source, target, *args, **kwargs):

        result = original(source, target, *args, **kwargs)

        event.set()

        return result

    monkeypatch.setattr(os, "rename", rename)

    stored = store(
        env,
        cancel_event=event,
    )

    assert event.is_set()

    assert Path(stored.file_path).is_file()
    assert lookup(env) == stored
    assert_no_staging(env)
