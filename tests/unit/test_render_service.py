"""Functional orchestration tests with persistent job manifests."""

from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.render_service import RenderService
from ai_film_studio.application.validator import (
    ValidatedShot,
    ValidatedStoryboard,
)
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    ManifestError,
    OutputCommittedError,
    OutputExistsError,
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.domain.progress import ProgressKind
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    canonical_duration,
)
from ai_film_studio.domain.render_request import RenderRequest
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)
from ai_film_studio.infrastructure.manifest import (
    LocalJobManifestRepository,
)
from ai_film_studio.infrastructure.render_workspace import (
    LocalRenderWorkspaceFactory,
)


@pytest.fixture
def env(tmp_path):
    root = tmp_path.resolve()

    jobs = root / "jobs"
    jobs.mkdir()

    repository = LocalJobManifestRepository(jobs)

    shots = tuple(
        Shot(
            shot_id=f"shot-{index:03d}",
            image_path=f"assets/{index}.png",
            duration_frames=frames,
        )
        for index, frames in enumerate((24, 48, 72), 1)
    )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-001",
        title="Orchestration Test",
        shots=shots,
    )

    assets = root / "assets"
    assets.mkdir()

    validated_shots = []

    for shot in shots:
        image = root / shot.image_path
        image.write_bytes(shot.shot_id.encode())

        validated_shots.append(
            ValidatedShot(
                shot=shot,
                image_path=image,
                audio_path=None,
            )
        )

    request = RenderRequest(
        storyboard=storyboard,
        output_path="film.mp4",
    )

    keys = {shot.shot_id: f"{index:064x}" for index, shot in enumerate(shots, 1)}

    paths = Mock()
    paths.resolve_output.return_value = root / "film.mp4"

    validator = Mock()

    validator.validate.return_value = ValidatedStoryboard(
        storyboard=storyboard,
        shots=tuple(validated_shots),
    )

    identity = Mock()
    identity.renderer_version = "intermediate-renderer-1"
    identity.ffmpeg_version = "ffmpeg version test"
    identity.storyboard_digest.return_value = "a" * 64

    identity.shot_key.side_effect = lambda shot, **kwargs: keys[shot.shot.shot_id]

    identities = Mock()
    identities.create.return_value = identity

    cache = Mock()
    cache.lookup.return_value = None

    registrar = Mock()

    def make_artifact(path, cache_key, **kwargs):
        from datetime import UTC, datetime

        return RenderArtifact(
            shot_id=kwargs["shot_id"],
            cache_key=cache_key,
            file_path=str(path),
            file_hash="b" * 64,
            frame_count=kwargs["expected_frames"],
            duration_seconds=canonical_duration(kwargs["expected_frames"]),
            file_size_bytes=path.stat().st_size,
            renderer_version=kwargs["renderer_version"],
            ffmpeg_version=kwargs["ffmpeg_version"],
            created_at=datetime.now(UTC),
        )

    cache.store.side_effect = make_artifact

    def register(path, *, cache_key, **kwargs):
        return make_artifact(path, cache_key, **kwargs)

    registrar.register.side_effect = register

    renderer = Mock()

    def render_shot(shot, image, audio, destination, **kwargs):
        destination.write_bytes(b"synthetic-mkv")

        return destination

    renderer.render.side_effect = render_shot

    video = Mock()
    audio = Mock()
    final = Mock()

    def compose(clips, destination, **kwargs):
        destination.write_bytes(b"synthetic-track")

        return destination

    video.compose.side_effect = compose
    audio.compose.side_effect = compose

    def publish(video_path, audio_path, target, **kwargs):
        target.write_bytes(b"synthetic-final")

        return target

    final.compose.side_effect = publish

    service = RenderService(
        path_resolver=paths,
        output_publisher=AtomicOutputPublisher(),
        storyboard_validator=validator,
        image_validator=Mock(),
        audio_validator=Mock(),
        identity_factory=identities,
        workspace_factory=LocalRenderWorkspaceFactory(jobs),
        manifest_repository=repository,
        artifact_cache=cache,
        artifact_registrar=registrar,
        shot_renderer=renderer,
        video_composer=video,
        audio_composer=audio,
        final_composer=final,
    )

    return {
        "root": root,
        "jobs": jobs,
        "repository": repository,
        "request": request,
        "identity": identity,
        "keys": keys,
        "validator": validator,
        "cache": cache,
        "registrar": registrar,
        "renderer": renderer,
        "video": video,
        "audio": audio,
        "final": final,
        "service": service,
        "events": [],
        "make_artifact": make_artifact,
    }


def run(env, request=None, **kwargs):
    return env["service"].render(
        request or env["request"],
        observer=kwargs.pop("observer", env["events"].append),
        **kwargs,
    )


def stored_job(env):
    paths = list(env["jobs"].glob("*/manifest.json"))

    assert len(paths) == 1

    return env["repository"].load(paths[0].parent.name)


def test_cold_cache_render(env):
    result = run(env)

    assert result.job.status == RenderStatus.COMPLETED
    assert result.total_frames == 144
    assert result.total_shots == 3
    assert result.cache_hits == 0
    assert result.rendered_shots == 3
    assert result.media_duration_seconds == 6

    assert Path(result.output_path).is_file()

    assert env["renderer"].render.call_count == 3
    assert env["cache"].lookup.call_count == 3
    assert env["cache"].store.call_count == 3

    env["registrar"].register.assert_not_called()

    assert stored_job(env) == result.job

    assert not (env["jobs"] / result.job.job_id / "workspace").exists()


def test_lifecycle_order(env):
    run(env)

    states = [event.status for event in env["events"] if event.kind == ProgressKind.STATE_CHANGED]

    assert states == [
        RenderStatus.PENDING,
        RenderStatus.VALIDATING,
        RenderStatus.RENDERING,
        RenderStatus.COMPOSING,
        RenderStatus.VERIFYING,
        RenderStatus.COMPLETED,
    ]


def test_progress_only_reports_persisted_artifacts(env):
    def observe(event):
        saved = env["repository"].load(event.job_id)

        assert saved.status == event.status

        assert saved.completed_shot_count == event.completed_shots

        assert saved.completed_frame_count == event.completed_frames

        env["events"].append(event)

    run(env, observer=observe)

    assert len(env["events"]) == 13

    rendered = [event for event in env["events"] if event.kind == ProgressKind.SHOT_RENDERED]

    assert [event.completed_frames for event in rendered] == [24, 72, 144]


def test_no_cache_mode(env):
    request = env["request"].model_copy(update={"use_cache": False})

    result = run(env, request)

    env["cache"].lookup.assert_not_called()
    env["cache"].store.assert_not_called()

    assert env["registrar"].register.call_count == 3
    assert result.rendered_shots == 3
    assert result.cache_hits == 0

    assert all(Path(artifact.file_path).is_file() for artifact in result.job.artifacts)


def test_warm_cache_reuse(env):
    first = run(env)

    artifacts = {artifact.shot_id: artifact for artifact in first.job.artifacts}

    env["cache"].lookup.side_effect = lambda key, **kwargs: artifacts[kwargs["shot_id"]]

    env["renderer"].render.reset_mock()
    env["cache"].store.reset_mock()

    request = env["request"].model_copy(
        update={
            "overwrite": True,
            "previous_job_id": first.job.job_id,
        }
    )

    second = run(env, request)

    assert second.job.job_id != first.job.job_id
    assert second.cache_hits == 3
    assert second.rendered_shots == 0

    env["renderer"].render.assert_not_called()
    env["cache"].store.assert_not_called()

    assert env["repository"].load(first.job.job_id) == first.job


def test_existing_output_rejected_before_render(env):
    target = env["root"] / "film.mp4"
    target.write_bytes(b"protected")

    with pytest.raises(OutputExistsError):
        run(env)

    assert target.read_bytes() == b"protected"

    env["renderer"].render.assert_not_called()

    assert not list(env["jobs"].glob("*/manifest.json"))


def test_invalid_assets_prevent_all_rendering(env):
    env["validator"].validate.side_effect = RenderError("Invalid storyboard asset.")

    with pytest.raises(
        RenderError,
        match="Invalid storyboard asset",
    ):
        run(env)

    env["renderer"].render.assert_not_called()
    env["cache"].lookup.assert_not_called()

    job = stored_job(env)

    assert job.status == RenderStatus.FAILED
    assert job.completed_shot_count == 0


def test_render_failure_preserves_completed_artifact(env):
    original = env["renderer"].render.side_effect

    def render(shot, *args, **kwargs):
        if shot.shot_id == "shot-002":
            raise RenderError("Synthetic shot render failure.")

        return original(shot, *args, **kwargs)

    env["renderer"].render.side_effect = render

    with pytest.raises(RenderError):
        run(env)

    job = stored_job(env)

    assert job.status == RenderStatus.FAILED
    assert job.failed_shot_id == "shot-002"
    assert job.completed_shots == ("shot-001",)

    assert Path(job.artifacts[0].file_path).is_file()

    env["final"].compose.assert_not_called()


def test_pre_cancelled_request(env):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        run(env, cancel_event=event)

    env["renderer"].render.assert_not_called()

    assert not list(env["jobs"].glob("*/manifest.json"))


def test_cancellation_preserves_committed_shots(env):
    event = Event()

    def observe(progress):
        if progress.kind == ProgressKind.SHOT_RENDERED:
            event.set()

    with pytest.raises(ProcessCancelledError):
        run(
            env,
            observer=observe,
            cancel_event=event,
        )

    job = stored_job(env)

    assert job.status == RenderStatus.CANCELLED
    assert job.completed_shots == ("shot-001",)

    assert env["renderer"].render.call_count == 1


def test_composition_preserves_storyboard_order(env):
    result = run(env)

    video_clips = env["video"].compose.call_args.args[0]

    audio_clips = env["audio"].compose.call_args.args[0]

    assert video_clips == audio_clips

    assert tuple(clip.frame_count for clip in video_clips) == (24, 48, 72)

    assert tuple(str(clip.path) for clip in video_clips) == tuple(
        artifact.file_path for artifact in result.job.artifacts
    )


def test_observer_failure_does_not_invalidate_render(env):
    observer = Mock(side_effect=RuntimeError("Synthetic observer failure."))

    result = run(
        env,
        observer=observer,
    )

    assert result.job.status == RenderStatus.COMPLETED
    assert Path(result.output_path).is_file()


def test_completion_failure_preserves_published_output(env, monkeypatch):
    original = env["repository"].update

    def update(previous, updated, **kwargs):
        if updated.status == RenderStatus.COMPLETED:
            raise ManifestError("Synthetic completion persistence failure.")

        return original(
            previous,
            updated,
            **kwargs,
        )

    monkeypatch.setattr(
        env["repository"],
        "update",
        update,
    )

    with pytest.raises(OutputCommittedError) as caught:
        run(env)

    assert Path(caught.value.output_path).read_bytes() == b"synthetic-final"

    assert isinstance(
        caught.value.persistence_error,
        ManifestError,
    )

    job = stored_job(env)

    assert job.status == RenderStatus.VERIFYING
    assert job.completed_shot_count == 3


def test_cancellation_after_publication_is_success(env):
    event = Event()

    original = env["final"].compose.side_effect

    def publish(*args, **kwargs):
        result = original(*args, **kwargs)

        event.set()

        return result

    env["final"].compose.side_effect = publish

    result = run(
        env,
        cancel_event=event,
    )

    assert event.is_set()
    assert result.job.status == RenderStatus.COMPLETED


def test_changed_source_identity_prevents_cache_store(env):
    original = env["identity"].shot_key.side_effect

    render = env["renderer"].render.side_effect

    def changed_render(*args, **kwargs):
        result = render(*args, **kwargs)

        env["identity"].shot_key.side_effect = lambda shot, **options: (
            "f" * 64 if shot.shot.shot_id == "shot-001" else original(shot, **options)
        )

        return result

    env["renderer"].render.side_effect = changed_render

    with pytest.raises(
        RenderError,
        match="Source identity changed",
    ):
        run(env)

    env["cache"].store.assert_not_called()

    job = stored_job(env)

    assert job.status == RenderStatus.FAILED
    assert job.completed_shot_count == 0


def test_cache_operational_failure_propagates(env):
    from ai_film_studio.domain.errors import CacheError

    error = CacheError("Synthetic cache failure.")

    env["cache"].lookup.side_effect = error

    with pytest.raises(CacheError) as caught:
        run(env)

    assert caught.value is error
    assert stored_job(env).status == RenderStatus.FAILED

    env["renderer"].render.assert_not_called()
    env["final"].compose.assert_not_called()


def test_ambiguous_media_validation_error_propagates(env):
    from ai_film_studio.domain.errors import MediaValidationError

    error = MediaValidationError("Ambiguous cached media validation failure.")

    env["cache"].lookup.side_effect = error

    with pytest.raises(MediaValidationError) as caught:
        run(env)

    assert caught.value is error

    env["renderer"].render.assert_not_called()
    env["cache"].store.assert_not_called()


def test_render_timeout_preserved(env):
    from ai_film_studio.domain.errors import ProcessTimeoutError

    error = ProcessTimeoutError("Synthetic FFmpeg timeout.")

    env["renderer"].render.side_effect = error

    with pytest.raises(ProcessTimeoutError) as caught:
        run(env)

    assert caught.value is error

    job = stored_job(env)

    assert job.status == RenderStatus.FAILED
    assert job.failed_shot_id == "shot-001"


def test_changed_tool_identity_prevents_cache_store(env):
    from ai_film_studio.domain.errors import DependencyError

    env["identity"].verify_tools.side_effect = [
        None,
        DependencyError("Media tools changed."),
    ]

    with pytest.raises(DependencyError):
        run(env)

    env["cache"].store.assert_not_called()
    env["final"].compose.assert_not_called()

    assert stored_job(env).completed_shot_count == 0


def test_manifest_artifact_update_failure(env, monkeypatch):
    original = env["repository"].update

    def update(previous, updated, **kwargs):
        if updated.completed_shot_count > previous.completed_shot_count:
            raise ManifestError("Synthetic artifact persistence failure.")

        return original(previous, updated, **kwargs)

    monkeypatch.setattr(
        env["repository"],
        "update",
        update,
    )

    with pytest.raises(ManifestError):
        run(env)

    job = stored_job(env)

    assert job.status == RenderStatus.FAILED
    assert job.completed_shot_count == 0

    assert env["cache"].store.call_count == 1

    assert not any(event.kind == ProgressKind.SHOT_RENDERED for event in env["events"])


def test_secondary_manifest_failure_preserves_original_error(env, monkeypatch):
    original = env["repository"].update

    render_error = RenderError("Original rendering failure.")

    env["renderer"].render.side_effect = render_error

    def update(previous, updated, **kwargs):
        if updated.status == RenderStatus.FAILED:
            raise ManifestError("Secondary persistence failure.")

        return original(previous, updated, **kwargs)

    monkeypatch.setattr(
        env["repository"],
        "update",
        update,
    )

    with pytest.raises(RenderError) as caught:
        run(env)

    assert caught.value is render_error

    assert stored_job(env).status == (RenderStatus.RENDERING)


@pytest.mark.parametrize(
    "component",
    ["video", "audio", "final"],
)
def test_composition_failure_preserves_artifacts(env, component):
    error = RenderError(f"Synthetic {component} composition failure.")

    env[component].compose.side_effect = error

    with pytest.raises(RenderError) as caught:
        run(env)

    assert caught.value is error

    job = stored_job(env)

    assert job.status == RenderStatus.FAILED
    assert job.completed_shot_count == 3
    assert job.failed_shot_id is None

    assert all(Path(artifact.file_path).is_file() for artifact in job.artifacts)

    assert not (env["root"] / "film.mp4").exists()


def test_render_failure_preserves_existing_output(env):
    target = env["root"] / "film.mp4"

    target.write_bytes(b"previous-valid-film")

    env["renderer"].render.side_effect = RenderError("Synthetic render failure.")

    request = env["request"].model_copy(update={"overwrite": True})

    with pytest.raises(RenderError):
        run(env, request)

    assert target.read_bytes() == (b"previous-valid-film")


def test_workspace_cleanup_failure_preserves_success(env, monkeypatch, caplog):
    from ai_film_studio.infrastructure.render_workspace import (
        LocalRenderWorkspace,
    )

    def cleanup(self):
        raise RenderError("Synthetic workspace cleanup failure.")

    monkeypatch.setattr(
        LocalRenderWorkspace,
        "cleanup",
        cleanup,
    )

    result = run(env)

    assert result.job.status == RenderStatus.COMPLETED
    assert Path(result.output_path).is_file()

    assert "Workspace cleanup failed" in caplog.text


def test_keyboard_interrupt_becomes_cancelled(env):
    env["renderer"].render.side_effect = KeyboardInterrupt()

    with pytest.raises(ProcessCancelledError):
        run(env)

    job = stored_job(env)

    assert job.status == RenderStatus.CANCELLED
    assert job.failed_shot_id is None


def test_missing_previous_job_rejected(env):
    request = env["request"].model_copy(update={"previous_job_id": "job-missing"})

    with pytest.raises(
        RenderError,
        match="previous job does not exist",
    ):
        run(env, request)

    env["renderer"].render.assert_not_called()


def test_unexpected_renderer_destination_rejected(env):
    env["renderer"].render.side_effect = None

    env["renderer"].render.return_value = env["root"] / "unexpected.mkv"

    with pytest.raises(
        RenderError,
        match="unexpected destination",
    ):
        run(env)

    env["cache"].store.assert_not_called()


def test_unexpected_composition_destination_rejected(env):
    env["video"].compose.side_effect = None

    env["video"].compose.return_value = env["root"] / "unexpected.mp4"

    with pytest.raises(
        RenderError,
        match="unexpected path",
    ):
        run(env)

    env["final"].compose.assert_not_called()


def test_duplicate_content_identity_reused_in_same_job(env):
    first, second, third = env["request"].storyboard.shots

    second = second.model_copy(
        update={
            "duration_frames": first.duration_frames,
        }
    )

    storyboard = env["request"].storyboard.model_copy(update={"shots": (first, second, third)})

    request = env["request"].model_copy(update={"storyboard": storyboard})

    validated = env["validator"].validate.return_value

    shots = list(validated.shots)

    shots[1] = ValidatedShot(
        shot=second,
        image_path=shots[0].image_path,
        audio_path=None,
    )

    env["validator"].validate.return_value = ValidatedStoryboard(
        storyboard=storyboard,
        shots=tuple(shots),
    )

    env["keys"][second.shot_id] = env["keys"][first.shot_id]

    stored = {}

    def store(path, cache_key, **kwargs):
        artifact = env["make_artifact"](path, cache_key, **kwargs)

        stored[cache_key] = artifact

        return artifact

    def lookup(cache_key, **kwargs):
        artifact = stored.get(cache_key)

        if artifact is None:
            return None

        return artifact.model_copy(update={"shot_id": kwargs["shot_id"]})

    env["cache"].store.side_effect = store
    env["cache"].lookup.side_effect = lookup

    result = run(env, request)

    assert result.cache_hits == 1
    assert result.rendered_shots == 2
    assert result.total_frames == 120

    assert env["renderer"].render.call_count == 2

    assert result.job.artifacts[0].file_path == (result.job.artifacts[1].file_path)


def test_published_event_precedes_completed_event(env):
    run(env)

    published = next(
        index
        for index, event in enumerate(env["events"])
        if event.kind == ProgressKind.OUTPUT_PUBLISHED
    )

    completed = next(
        index for index, event in enumerate(env["events"]) if event.status == RenderStatus.COMPLETED
    )

    assert published < completed


def test_no_cache_registration_failure_preserves_error(env):
    error = RenderError("Synthetic artifact registration failure.")

    env["registrar"].register.side_effect = error

    request = env["request"].model_copy(update={"use_cache": False})

    with pytest.raises(RenderError) as caught:
        run(env, request)

    assert caught.value is error

    env["cache"].lookup.assert_not_called()
    env["cache"].store.assert_not_called()

    assert stored_job(env).completed_shot_count == 0
