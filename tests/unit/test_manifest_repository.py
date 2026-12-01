"""Persistent manifest repository behavior and atomicity tests."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    ManifestConflictError,
    ManifestError,
    ProcessCancelledError,
)
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
    canonical_duration,
)
from ai_film_studio.infrastructure.manifest import (
    LocalJobManifestRepository,
)

TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def environment(tmp_path):
    root = tmp_path.resolve() / "jobs"

    repository = LocalJobManifestRepository(root)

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

    validating = job.transition(
        RenderStatus.VALIDATING,
        updated_at=TIME + timedelta(seconds=1),
    )

    rendering = validating.transition(
        RenderStatus.RENDERING,
        updated_at=TIME + timedelta(seconds=2),
    )

    artifact = RenderArtifact(
        shot_id="shot-001",
        cache_key="b" * 64,
        file_path=".cache/artifacts/example.mkv",
        file_hash="c" * 64,
        frame_count=240,
        duration_seconds=canonical_duration(240),
        file_size_bytes=1024,
        renderer_version="intermediate-renderer-1",
        ffmpeg_version="ffmpeg version test",
        created_at=TIME,
    )

    recorded = rendering.record_artifact(
        artifact,
        updated_at=TIME + timedelta(seconds=3),
    )

    return {
        "root": root,
        "repository": repository,
        "manifest": root / job.job_id / "manifest.json",
        "job": job,
        "validating": validating,
        "rendering": rendering,
        "recorded": recorded,
    }


def assert_clean(env):
    assert not list(env["root"].rglob(".manifest-*.tmp"))


def create(env):
    env["repository"].create(env["job"])


def progress_to_recorded(env):
    create(env)

    for previous, updated in (
        ("job", "validating"),
        ("validating", "rendering"),
        ("rendering", "recorded"),
    ):
        env["repository"].update(
            env[previous],
            env[updated],
        )


def test_root_created(environment):
    assert environment["root"].is_dir()


def test_missing_job_returns_none(environment):
    env = environment

    assert env["repository"].load("job-001") is None

    assert not env["manifest"].parent.exists()


def test_create_and_load(environment):
    env = environment

    create(env)

    assert env["manifest"].is_file()

    assert env["repository"].load("job-001") == env["job"]

    assert_clean(env)


def test_duplicate_create_preserves_bytes(environment):
    env = environment

    create(env)

    before = env["manifest"].read_bytes()

    with pytest.raises(ManifestConflictError):
        create(env)

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_nonpending_create_rejected(environment):
    env = environment

    with pytest.raises(ManifestConflictError):
        env["repository"].create(env["rendering"])

    assert not env["manifest"].exists()


def test_missing_update_rejected(environment):
    env = environment

    with pytest.raises(ManifestConflictError):
        env["repository"].update(
            env["job"],
            env["validating"],
        )

    assert not env["manifest"].exists()


def test_authorized_update(environment):
    env = environment

    create(env)

    env["repository"].update(
        env["job"],
        env["validating"],
    )

    assert env["repository"].load("job-001") == env["validating"]

    assert_clean(env)


def test_stale_update_rejected(environment):
    env = environment

    progress_to_recorded(env)

    before = env["manifest"].read_bytes()

    with pytest.raises(ManifestConflictError):
        env["repository"].update(
            env["job"],
            env["validating"],
        )

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_reopen_preserves_recorded_artifact(environment):
    env = environment

    progress_to_recorded(env)

    reopened = LocalJobManifestRepository(env["root"])

    assert reopened.load("job-001") == env["recorded"]


def test_complete_job_lifecycle(environment):
    env = environment

    progress_to_recorded(env)

    current = env["recorded"]

    for offset, status in enumerate(
        [
            RenderStatus.COMPOSING,
            RenderStatus.VERIFYING,
            RenderStatus.COMPLETED,
        ],
        start=4,
    ):
        updated = current.transition(
            status,
            updated_at=TIME + timedelta(seconds=offset),
        )

        env["repository"].update(
            current,
            updated,
        )

        assert env["repository"].load("job-001") == updated

        current = updated

    assert current.is_terminal
    assert current.completed_frame_count == 240

    assert_clean(env)


@pytest.mark.parametrize(
    "status",
    [RenderStatus.FAILED, RenderStatus.CANCELLED],
)
def test_terminal_state_preserves_history(environment, status):
    env = environment

    progress_to_recorded(env)

    terminal = env["recorded"].transition(
        status,
        updated_at=TIME + timedelta(seconds=4),
        error_message="Synthetic interruption.",
    )

    env["repository"].update(
        env["recorded"],
        terminal,
    )

    restored = env["repository"].load("job-001")

    assert restored == terminal
    assert restored.artifacts == env["recorded"].artifacts

    with pytest.raises(ManifestConflictError):
        env["repository"].update(
            terminal,
            env["recorded"],
        )

    assert env["repository"].load("job-001") == terminal


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"invalid-json",
        b'{"job_id":"job-001",',
        b'{"job_id":"a","job_id":"b"}',
        b"x" * (4 * 1024 * 1024 + 1),
    ],
)
def test_corrupt_manifest_preserved(environment, content):
    env = environment

    create(env)

    env["manifest"].write_bytes(content)

    with pytest.raises(ManifestError):
        env["repository"].load("job-001")

    with pytest.raises(ManifestError):
        create(env)

    assert env["manifest"].read_bytes() == content


def test_failed_replace_preserves_previous_manifest(environment, monkeypatch):
    env = environment

    create(env)

    before = env["manifest"].read_bytes()

    def fail(*args, **kwargs):
        raise OSError("Synthetic replace failure.")

    monkeypatch.setattr(os, "replace", fail)

    with pytest.raises(ManifestError):
        env["repository"].update(
            env["job"],
            env["validating"],
        )

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_failed_initial_link_cleans_staging(environment, monkeypatch):
    env = environment

    def fail(*args, **kwargs):
        raise OSError("Synthetic hard-link failure.")

    monkeypatch.setattr(os, "link", fail)

    with pytest.raises(ManifestError):
        create(env)

    assert not env["manifest"].exists()

    assert_clean(env)


def test_fsync_failure_preserves_manifest(environment, monkeypatch):
    env = environment

    create(env)

    before = env["manifest"].read_bytes()

    def fail(*args, **kwargs):
        raise OSError("Synthetic fsync failure.")

    monkeypatch.setattr(os, "fsync", fail)

    with pytest.raises(ManifestError):
        env["repository"].update(
            env["job"],
            env["validating"],
        )

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


@pytest.mark.parametrize(
    "operation",
    ["create", "load", "update"],
)
def test_pre_cancelled_operation(environment, operation):
    env = environment

    event = Event()
    event.set()

    repository = env["repository"]

    with pytest.raises(ProcessCancelledError):
        if operation == "create":
            repository.create(
                env["job"],
                cancel_event=event,
            )

        elif operation == "load":
            repository.load(
                "job-001",
                cancel_event=event,
            )

        else:
            repository.update(
                env["job"],
                env["validating"],
                cancel_event=event,
            )

    assert not env["manifest"].exists()


def test_cancel_after_staging_preserves_manifest(environment, monkeypatch):
    env = environment

    create(env)

    before = env["manifest"].read_bytes()

    event = Event()

    original = os.fsync

    def fsync(fd):
        original(fd)
        event.set()

    monkeypatch.setattr(os, "fsync", fsync)

    with pytest.raises(ProcessCancelledError):
        env["repository"].update(
            env["job"],
            env["validating"],
            cancel_event=event,
        )

    assert env["manifest"].read_bytes() == before

    assert_clean(env)


def test_cancellation_after_replace_commit(environment, monkeypatch):
    env = environment

    create(env)

    event = Event()

    original = os.replace

    def replace(source, target, *args, **kwargs):
        original(source, target, *args, **kwargs)
        event.set()

    monkeypatch.setattr(os, "replace", replace)

    env["repository"].update(
        env["job"],
        env["validating"],
        cancel_event=event,
    )

    assert event.is_set()

    assert env["repository"].load("job-001") == env["validating"]

    assert_clean(env)


def test_cancellation_after_create_commit(environment, monkeypatch):
    env = environment

    event = Event()

    original = os.link

    def link(source, target, *args, **kwargs):
        original(source, target, *args, **kwargs)
        event.set()

    monkeypatch.setattr(os, "link", link)

    env["repository"].create(
        env["job"],
        cancel_event=event,
    )

    assert event.is_set()

    assert env["repository"].load("job-001") == env["job"]

    assert_clean(env)


def test_abandoned_staging_does_not_override_manifest(environment):
    env = environment

    create(env)

    abandoned = env["manifest"].parent / ".manifest-abandoned.tmp"

    abandoned.write_bytes(b"incomplete-json")

    assert env["repository"].load("job-001") == env["job"]

    assert abandoned.read_bytes() == b"incomplete-json"


def test_independent_jobs_preserved(environment):
    env = environment

    create(env)

    second = env["job"].model_copy(
        update={
            "job_id": "job-002",
            "output_path": "output/second.mp4",
        }
    )

    env["repository"].create(second)

    assert env["repository"].load("job-001") == env["job"]

    assert env["repository"].load("job-002") == second


def test_metadata_paths_not_opened(environment, monkeypatch):
    env = environment

    progress_to_recorded(env)

    original = Path.open

    def open_file(path, *args, **kwargs):
        assert path.name == "manifest.json"

        return original(
            path,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(Path, "open", open_file)

    assert env["repository"].load("job-001") == env["recorded"]
