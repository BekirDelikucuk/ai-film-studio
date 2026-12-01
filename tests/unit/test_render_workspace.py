"""Filesystem tests for private local render workspaces."""

from datetime import UTC, datetime
from pathlib import Path
from threading import Event

import pytest

from ai_film_studio.application.validator import ValidatedShot
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    ManifestError,
    ProcessCancelledError,
    RenderError,
    UnsafePathError,
)
from ai_film_studio.domain.models import Shot
from ai_film_studio.domain.render_job import RenderJob
from ai_film_studio.infrastructure import render_workspace
from ai_film_studio.infrastructure.manifest import (
    LocalJobManifestRepository,
)
from ai_film_studio.infrastructure.render_workspace import (
    LocalRenderWorkspaceFactory,
)


@pytest.fixture
def env(tmp_path):
    root = tmp_path.resolve()

    assets = root / "assets"
    assets.mkdir()

    image = assets / "source.png"
    audio = assets / "source.wav"

    image.write_bytes(b"synthetic-image-content")
    audio.write_bytes(b"synthetic-audio-content")

    jobs = root / "jobs"
    repository = LocalJobManifestRepository(jobs)

    now = datetime.now(UTC)

    job = RenderJob(
        schema_version="1.0",
        job_id="job-001",
        storyboard_id="pilot-001",
        storyboard_hash="a" * 64,
        status=RenderStatus.PENDING,
        created_at=now,
        updated_at=now,
        output_path=str(root / "film.mp4"),
    )

    repository.create(job)

    shot = Shot(
        shot_id="arbitrary/shot:identifier",
        image_path="assets/source.png",
        audio_path="assets/source.wav",
        duration_frames=240,
    )

    validated = ValidatedShot(
        shot=shot,
        image_path=image,
        audio_path=audio,
    )

    factory = LocalRenderWorkspaceFactory(jobs)
    workspace = factory.create(job.job_id)

    return {
        "root": root,
        "jobs": jobs,
        "job": job,
        "repository": repository,
        "factory": factory,
        "workspace": workspace,
        "shot": validated,
        "manifest": jobs / job.job_id / "manifest.json",
    }


def snapshot(env, index=1, **kwargs):
    return env["workspace"].snapshot(
        env["shot"],
        index=index,
        **kwargs,
    )


def test_workspace_layout(env):
    workspace = env["workspace"]

    parent = env["manifest"].parent

    assert workspace.video_path == (parent / "workspace" / "video.mp4")

    assert workspace.audio_path == (parent / "workspace" / "audio.mp4")

    assert workspace.artifact_path(1) == (parent / "artifacts" / "shot-000001.mkv")


def test_generated_names_ignore_shot_identifier(env):
    result = snapshot(env)

    assert result.image_path.name == "shot-000001.png"
    assert result.audio_path.name == "shot-000001.wav"
    assert result.shot == env["shot"].shot


def test_snapshot_preserves_source_bytes(env):
    result = snapshot(env)

    assert result.image_path.read_bytes() == (env["shot"].image_path.read_bytes())

    assert result.audio_path.read_bytes() == (env["shot"].audio_path.read_bytes())


def test_source_changes_do_not_change_snapshot(env):
    result = snapshot(env)

    before = result.image_path.read_bytes()

    env["shot"].image_path.write_bytes(b"changed-image")

    assert result.image_path.read_bytes() == before


def test_snapshot_without_audio(env):
    original = env["shot"]

    silent = ValidatedShot(
        shot=original.shot.model_copy(update={"audio_path": None}),
        image_path=original.image_path,
        audio_path=None,
    )

    result = env["workspace"].snapshot(
        silent,
        index=1,
    )

    assert result.audio_path is None
    assert result.image_path.is_file()


def test_duplicate_snapshot_rejected(env):
    result = snapshot(env)

    before = result.image_path.read_bytes()

    with pytest.raises(RenderError):
        snapshot(env)

    assert result.image_path.read_bytes() == before


def test_distinct_snapshot_indices(env):
    first = snapshot(env, index=1)
    second = snapshot(env, index=2)

    assert first.image_path != second.image_path
    assert first.audio_path != second.audio_path


@pytest.mark.parametrize(
    "index",
    [0, -1, 1000000, True, False, 1.0, "1", None],
)
def test_invalid_artifact_index(env, index):
    with pytest.raises(RenderError):
        env["workspace"].artifact_path(index)


@pytest.mark.parametrize("index", [1, 999999])
def test_valid_index_boundaries(env, index):
    path = env["workspace"].artifact_path(index)

    assert path.name == f"shot-{index:06d}.mkv"


def test_missing_job_rejected(env):
    with pytest.raises(UnsafePathError):
        env["factory"].create("job-missing")


def test_job_without_manifest_rejected(env):
    directory = env["jobs"] / "job-empty"
    directory.mkdir()

    with pytest.raises(RenderError):
        env["factory"].create("job-empty")


@pytest.mark.parametrize(
    "job_id",
    ["../escape", "Job-001", "nul", "", "a" * 65],
)
def test_unsafe_job_identifier_rejected(env, job_id):
    with pytest.raises(ManifestError):
        env["factory"].create(job_id)


def test_duplicate_workspace_rejected(env):
    with pytest.raises(RenderError):
        env["factory"].create(env["job"].job_id)


def test_pre_cancelled_snapshot_creates_no_files(env):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        snapshot(env, cancel_event=event)

    assert list(env["workspace"].video_path.parent.joinpath("inputs").iterdir()) == []


def test_invalid_snapshot_argument(env):
    with pytest.raises(RenderError):
        env["workspace"].snapshot(
            None,
            index=1,
        )


def test_unsupported_image_extension(env):
    original = env["shot"]

    invalid = ValidatedShot(
        shot=original.shot,
        image_path=original.image_path.with_suffix(".gif"),
        audio_path=original.audio_path,
    )

    with pytest.raises(RenderError):
        env["workspace"].snapshot(
            invalid,
            index=1,
        )


def test_unsupported_audio_extension(env):
    original = env["shot"]

    invalid = ValidatedShot(
        shot=original.shot,
        image_path=original.image_path,
        audio_path=original.audio_path.with_suffix(".mp3"),
    )

    with pytest.raises(RenderError):
        env["workspace"].snapshot(
            invalid,
            index=1,
        )


def test_audio_presence_mismatch(env):
    original = env["shot"]

    invalid = ValidatedShot(
        shot=original.shot,
        image_path=original.image_path,
        audio_path=None,
    )

    with pytest.raises(RenderError):
        env["workspace"].snapshot(
            invalid,
            index=1,
        )


@pytest.mark.parametrize(
    "empty",
    [False, True],
)
def test_missing_or_empty_source(env, empty):
    source = env["shot"].image_path

    if empty:
        source.write_bytes(b"")
    else:
        source.unlink()

    with pytest.raises(RenderError):
        snapshot(env)


def test_snapshot_target_not_overwritten(env):
    destination = env["workspace"].video_path.parent / "inputs" / "shot-000001.png"

    destination.write_bytes(b"protected")

    with pytest.raises(RenderError):
        snapshot(env)

    assert destination.read_bytes() == b"protected"


def test_snapshot_write_failure(env, monkeypatch):
    original = Path.open

    def open_file(path, *args, **kwargs):
        if path.name == "shot-000001.png":
            raise PermissionError("Synthetic snapshot write denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)

    with pytest.raises(RenderError):
        snapshot(env)

    assert env["shot"].image_path.is_file()


def test_snapshot_hash_mismatch_rejected(env, monkeypatch):
    original = render_workspace.hash_file

    def hash_file(path, **kwargs):
        if path.name == "shot-000001.png":
            return "f" * 64

        return original(path, **kwargs)

    monkeypatch.setattr(
        render_workspace,
        "hash_file",
        hash_file,
    )

    with pytest.raises(
        RenderError,
        match="Snapshot content differs",
    ):
        snapshot(env)

    assert not (env["workspace"].video_path.parent / "inputs" / "shot-000001.png").exists()


def test_cleanup_preserves_manifest_and_artifacts(env):
    workspace = env["workspace"]

    snapshot(env)

    artifact = workspace.artifact_path(1)
    artifact.write_bytes(b"persistent-artifact")

    workspace.video_path.write_bytes(b"video")
    workspace.audio_path.write_bytes(b"audio")

    before = env["manifest"].read_bytes()

    workspace.cleanup()

    assert not workspace.video_path.parent.exists()
    assert artifact.read_bytes() == b"persistent-artifact"
    assert env["manifest"].read_bytes() == before
    assert env["repository"].load("job-001") == env["job"]
    assert env["shot"].image_path.is_file()
    assert env["shot"].audio_path.is_file()


def test_cleanup_is_idempotent(env):
    workspace = env["workspace"]

    workspace.cleanup()
    workspace.cleanup()

    assert not workspace.video_path.parent.exists()


def test_closed_workspace_rejects_snapshot(env):
    env["workspace"].cleanup()

    with pytest.raises(RenderError):
        snapshot(env)


def test_cleanup_failure_is_reported(env, monkeypatch):
    def fail(*args, **kwargs):
        raise PermissionError("Synthetic cleanup failure.")

    monkeypatch.setattr(
        render_workspace.shutil,
        "rmtree",
        fail,
    )

    with pytest.raises(RenderError):
        env["workspace"].cleanup()

    assert env["manifest"].is_file()
    assert env["workspace"].video_path.parent.exists()
