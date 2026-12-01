"""Filesystem security tests for persistent job manifests."""

import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    ManifestConflictError,
    ManifestError,
    ProcessCancelledError,
    UnsafePathError,
)
from ai_film_studio.domain.render_job import RenderJob
from ai_film_studio.infrastructure.manifest import (
    LocalJobManifestRepository,
)

TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def env(tmp_path):
    root = tmp_path.resolve()
    jobs = root / "jobs"

    repository = LocalJobManifestRepository(jobs)

    job = RenderJob(
        schema_version="1.0",
        job_id="job-001",
        storyboard_id="pilot-001",
        storyboard_hash="a" * 64,
        status=RenderStatus.PENDING,
        created_at=TIME,
        updated_at=TIME,
        output_path="output/pilot.mp4",
    )

    updated = job.transition(
        RenderStatus.VALIDATING,
        updated_at=TIME + timedelta(seconds=1),
    )

    return {
        "root": root,
        "jobs": jobs,
        "repository": repository,
        "job": job,
        "updated": updated,
        "manifest": jobs / "job-001" / "manifest.json",
    }


def create(env):
    env["repository"].create(env["job"])


def update(env, **kwargs):
    env["repository"].update(
        env["job"],
        env["updated"],
        **kwargs,
    )


def load(env):
    return env["repository"].load("job-001")


def assert_clean(env):
    assert not list(env["jobs"].rglob(".manifest-*.tmp"))


@pytest.mark.parametrize(
    "root",
    [None, "jobs", Path("relative/jobs")],
)
def test_invalid_root(root):
    with pytest.raises(UnsafePathError):
        LocalJobManifestRepository(root)


@pytest.mark.parametrize(
    "component",
    [
        "..",
        "NUL",
        "CON",
        "trailing.",
        "trailing ",
        "bad:name",
    ],
)
def test_unsafe_root_component(tmp_path, component):
    root = tmp_path.resolve() / component

    with pytest.raises(UnsafePathError):
        LocalJobManifestRepository(root)


def test_root_is_regular_file(tmp_path):
    root = tmp_path.resolve() / "jobs"

    root.write_bytes(b"protected")

    with pytest.raises(UnsafePathError):
        LocalJobManifestRepository(root)

    assert root.read_bytes() == b"protected"


def test_root_symlink(tmp_path):
    root = tmp_path.resolve()

    outside = root / "outside"
    outside.mkdir()

    alias = root / "jobs"

    alias.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        LocalJobManifestRepository(alias)

    assert list(outside.iterdir()) == []


def test_root_parent_symlink(tmp_path):
    root = tmp_path.resolve()

    outside = root / "outside"
    outside.mkdir()

    alias = root / "alias"

    alias.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        LocalJobManifestRepository(alias / "jobs")

    assert list(outside.iterdir()) == []


def test_job_directory_symlink(env):
    outside = env["root"] / "outside"
    outside.mkdir()

    directory = env["manifest"].parent

    directory.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(UnsafePathError):
        load(env)

    with pytest.raises(UnsafePathError):
        create(env)

    assert list(outside.iterdir()) == []


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_job_directory_junction(env):
    outside = env["root"] / "outside"
    outside.mkdir()

    junction = env["manifest"].parent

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
        timeout=15,
        check=False,
    )

    assert result.returncode == 0

    try:
        with pytest.raises(UnsafePathError):
            load(env)

        with pytest.raises(UnsafePathError):
            create(env)

        assert list(outside.iterdir()) == []

    finally:
        os.rmdir(junction)


def test_manifest_symlink_rejected(env):
    create(env)

    manifest = env["manifest"]

    outside = env["root"] / "protected.json"

    original = manifest.read_bytes()

    outside.write_bytes(original)

    manifest.unlink()
    manifest.symlink_to(outside)

    with pytest.raises(UnsafePathError):
        load(env)

    with pytest.raises(UnsafePathError):
        update(env)

    assert outside.read_bytes() == original
    assert manifest.is_symlink()


def test_dangling_manifest_symlink_rejected(env):
    manifest = env["manifest"]
    manifest.parent.mkdir()

    outside = env["root"] / "missing.json"

    manifest.symlink_to(outside)

    with pytest.raises(UnsafePathError):
        load(env)

    with pytest.raises(UnsafePathError):
        create(env)

    assert not outside.exists()


def test_manifest_directory_rejected(env):
    env["manifest"].mkdir(parents=True)

    with pytest.raises(UnsafePathError):
        load(env)

    with pytest.raises(UnsafePathError):
        create(env)

    assert env["manifest"].is_dir()


def test_job_directory_is_file(env):
    directory = env["manifest"].parent

    directory.write_bytes(b"protected")

    with pytest.raises(UnsafePathError):
        load(env)

    with pytest.raises(UnsafePathError):
        create(env)

    assert directory.read_bytes() == b"protected"


def test_manifest_read_denied(env, monkeypatch):
    create(env)

    before = env["manifest"].read_bytes()

    original = Path.open

    def open_file(path, *args, **kwargs):
        if path == env["manifest"]:
            raise PermissionError("Synthetic manifest read denial.")

        return original(path, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(Path, "open", open_file)

        with pytest.raises(ManifestError):
            load(env)

        with pytest.raises(ManifestError):
            update(env)

    assert env["manifest"].read_bytes() == before


def test_manifest_inspection_denied(env, monkeypatch):
    create(env)

    original = Path.lstat

    def lstat(path):
        if path == env["manifest"]:
            raise PermissionError("Synthetic inspection denial.")

        return original(path)

    monkeypatch.setattr(Path, "lstat", lstat)

    with pytest.raises(ManifestError):
        load(env)


def test_manifest_directory_creation_denied(env, monkeypatch):
    original = Path.mkdir

    def mkdir(path, *args, **kwargs):
        if path == env["manifest"].parent:
            raise PermissionError("Synthetic directory denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir)

    with pytest.raises(ManifestError):
        create(env)

    assert not env["manifest"].exists()


def test_staging_write_denied(env, monkeypatch):
    create(env)

    before = env["manifest"].read_bytes()

    original = Path.open

    def open_file(path, *args, **kwargs):
        if path.name.startswith(".manifest-"):
            raise PermissionError("Synthetic staging denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)

    with pytest.raises(ManifestError):
        update(env)

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_manifest_fstat_failure(env, monkeypatch):
    create(env)

    def fail(*args, **kwargs):
        raise OSError("Synthetic fstat failure.")

    with monkeypatch.context() as context:
        context.setattr(os, "fstat", fail)

        with pytest.raises(ManifestError):
            load(env)

    assert load(env) == env["job"]


@pytest.mark.parametrize(
    "failure_call",
    [1, 2],
)
def test_manifest_signature_change(env, monkeypatch, failure_call):
    create(env)

    repository = env["repository"]

    original = repository._signature

    calls = 0

    def signature(metadata):
        nonlocal calls

        calls += 1

        result = original(metadata)

        if calls == failure_call + 1:
            return (
                *result[:-1],
                result[-1] + 1,
            )

        return result

    with monkeypatch.context() as context:
        context.setattr(
            repository,
            "_signature",
            signature,
        )

        with pytest.raises(ManifestError):
            load(env)

    assert load(env) == env["job"]


def test_manifest_changed_after_read(env, monkeypatch):
    create(env)

    repository = env["repository"]

    original = repository._signature

    calls = 0

    def signature(metadata):
        nonlocal calls

        calls += 1

        result = original(metadata)

        if calls == 4:
            return (
                *result[:-1],
                result[-1] + 1,
            )

        return result

    with monkeypatch.context() as context:
        context.setattr(
            repository,
            "_signature",
            signature,
        )

        with pytest.raises(ManifestError):
            load(env)

    assert load(env) == env["job"]


def test_staged_snapshot_mismatch(env, monkeypatch):
    create(env)

    repository = env["repository"]

    before = env["manifest"].read_bytes()

    original = repository._read_snapshot

    def read_snapshot(path, **kwargs):
        if path.name.startswith(".manifest-"):
            return env["job"]

        return original(path, **kwargs)

    monkeypatch.setattr(
        repository,
        "_read_snapshot",
        read_snapshot,
    )

    with pytest.raises(
        ManifestError,
        match="read-back mismatch",
    ):
        update(env)

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_expected_state_rechecked_before_commit(env, monkeypatch):
    create(env)

    repository = env["repository"]

    before = env["manifest"].read_bytes()

    original = repository.load

    calls = 0

    def load_snapshot(*args, **kwargs):
        nonlocal calls

        calls += 1

        if calls == 2:
            return env["updated"]

        return original(*args, **kwargs)

    monkeypatch.setattr(
        repository,
        "load",
        load_snapshot,
    )

    with pytest.raises(ManifestConflictError):
        update(env)

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_initial_publication_no_replace_conflict(env, monkeypatch):
    def fail(*args, **kwargs):
        raise FileExistsError("Synthetic destination conflict.")

    monkeypatch.setattr(os, "link", fail)

    with pytest.raises(ManifestConflictError):
        create(env)

    assert not env["manifest"].exists()

    assert_clean(env)


def test_cancel_after_read_before_publication(env, monkeypatch):
    create(env)

    repository = env["repository"]

    before = env["manifest"].read_bytes()

    event = Event()

    original = repository._read_snapshot

    def read_snapshot(path, **kwargs):
        result = original(path, **kwargs)

        if path.name.startswith(".manifest-"):
            event.set()

        return result

    monkeypatch.setattr(
        repository,
        "_read_snapshot",
        read_snapshot,
    )

    with pytest.raises(ProcessCancelledError):
        update(env, cancel_event=event)

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_failed_precommit_cleanup_reported(env, monkeypatch):
    create(env)

    before = env["manifest"].read_bytes()

    original_unlink = Path.unlink

    def unlink(path, *args, **kwargs):
        if path.name.startswith(".manifest-"):
            raise PermissionError("Synthetic cleanup denial.")

        return original_unlink(path, *args, **kwargs)

    def replace(*args, **kwargs):
        raise OSError("Synthetic replace failure.")

    with monkeypatch.context() as context:
        context.setattr(Path, "unlink", unlink)

        context.setattr(os, "replace", replace)

        with pytest.raises(ManifestError):
            update(env)

    assert env["manifest"].read_bytes() == before

    leftovers = list(env["manifest"].parent.glob(".manifest-*.tmp"))

    assert len(leftovers) == 1

    leftovers[0].unlink()

    assert_clean(env)


def test_postcommit_cleanup_failure_not_false_failure(env, monkeypatch):
    original_unlink = Path.unlink

    def unlink(path, *args, **kwargs):
        if path.name.startswith(".manifest-"):
            raise PermissionError("Synthetic postcommit cleanup denial.")

        return original_unlink(path, *args, **kwargs)

    with monkeypatch.context() as context:
        context.setattr(Path, "unlink", unlink)

        create(env)

    assert load(env) == env["job"]

    leftovers = list(env["manifest"].parent.glob(".manifest-*.tmp"))

    assert len(leftovers) == 1

    leftovers[0].unlink()

    assert load(env) == env["job"]

    assert_clean(env)
