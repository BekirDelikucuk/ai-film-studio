"""Real local media and persistent job recovery integration tests."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from time import perf_counter

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.application.recovery import (
    RecoveryReconciler,
)
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    ProcessCancelledError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
    Storyboard,
)
from ai_film_studio.domain.render_job import RenderJob
from ai_film_studio.infrastructure.artifact_cache import (
    LocalArtifactCache,
)
from ai_film_studio.infrastructure.audio_normalizer import (
    FFmpegAudioNormalizer,
)
from ai_film_studio.infrastructure.audio_validator import (
    WaveAudioValidator,
)
from ai_film_studio.infrastructure.cache_keys import (
    RENDERER_VERSION,
    build_cache_key,
    hash_file,
    inspect_tool_identity,
    storyboard_hash,
)
from ai_film_studio.infrastructure.complete_shot_renderer import (
    FFmpegCompleteShotRenderer,
)
from ai_film_studio.infrastructure.complete_shot_verifier import (
    FFmpegCompleteShotVerifier,
)
from ai_film_studio.infrastructure.decode_validator import (
    FFmpegDecodeValidator,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegDiscovery
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.manifest import (
    LocalJobManifestRepository,
)
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import (
    FFmpegShotRenderer,
)


@pytest.fixture(scope="module")
def media_tools():
    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()

    identity = inspect_tool_identity(tools, runner)

    probe = FFprobeAdapter(tools.ffprobe, runner)

    decoder = FFmpegDecodeValidator(tools.ffmpeg, runner)

    verifier = FFmpegCompleteShotVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
        decoder,
    )

    video = FFmpegShotRenderer(
        tools.ffmpeg,
        runner,
        probe,
        decoder,
    )

    audio = FFmpegAudioNormalizer(
        tools.ffmpeg,
        runner,
        probe,
        decoder,
        WaveAudioValidator(),
    )

    renderer = FFmpegCompleteShotRenderer(
        tools.ffmpeg,
        runner,
        video,
        audio,
        verifier,
    )

    return {
        "identity": identity,
        "verifier": verifier,
        "renderer": renderer,
    }


def prepare(root, media_tools, frames=24):
    root = root.resolve()

    assets = root / "assets"
    assets.mkdir(parents=True)

    rendered = root / "rendered"
    rendered.mkdir()

    cache = LocalArtifactCache(
        root / ".cache",
        media_tools["verifier"],
    )

    repository = LocalJobManifestRepository(root / ".cache" / "jobs")

    profile = OutputProfile()

    shots = []

    motions = (
        "static",
        "zoom_in",
        "pan_left",
        "zoom_out",
        "pan_right",
        "static",
    )

    for index, motion in enumerate(motions, 1):
        shot_id = f"shot-{index:03d}"

        image_path = assets / f"{shot_id}.png"

        image = Image.new(
            "RGB",
            (640, 360),
            (25 * index, 80, 140),
        )

        draw = ImageDraw.Draw(image)

        draw.rectangle(
            (
                40 + index * 12,
                40,
                380,
                280,
            ),
            fill=(180, 120, 65),
        )

        image.save(image_path)

        shots.append(
            Shot(
                shot_id=shot_id,
                image_path=f"assets/{shot_id}.png",
                duration_frames=frames,
                camera_motion=motion,
            )
        )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-recovery",
        title="Recovery Integration",
        shots=tuple(shots),
    )

    keys = {
        shot.shot_id: build_cache_key(
            shot,
            root / shot.image_path,
            None,
            profile=profile,
            tools=media_tools["identity"],
        )
        for shot in storyboard.shots
    }

    return {
        "root": root,
        "cache": cache,
        "repository": repository,
        "storyboard": storyboard,
        "profile": profile,
        "keys": keys,
        "tools": media_tools,
        "rendered": rendered,
    }


def render_and_store(env, shot):
    root = env["root"]

    source = env["rendered"] / f"{shot.shot_id}.mkv"

    env["tools"]["renderer"].render(
        shot,
        root / shot.image_path,
        None,
        source,
        profile=env["profile"],
    )

    return env["cache"].store(
        source,
        env["keys"][shot.shot_id],
        shot_id=shot.shot_id,
        expected_frames=shot.frame_count,
        profile=env["profile"],
        renderer_version=RENDERER_VERSION,
        ffmpeg_version=(env["tools"]["identity"].ffmpeg_version),
    )


def reconcile(env, previous, **updates):
    parameters = {
        "storyboard_hash": storyboard_hash(env["storyboard"]),
        "cache_keys": env["keys"],
        "profile": env["profile"],
        "renderer_version": RENDERER_VERSION,
        "ffmpeg_version": (env["tools"]["identity"].ffmpeg_version),
        "previous_job": previous,
    }

    parameters.update(updates)

    return RecoveryReconciler(env["cache"]).reconcile(
        env["storyboard"],
        **parameters,
    )


def execute_recovery_scenario(
    root,
    media_tools,
    frames=24,
):
    env = prepare(
        root,
        media_tools,
        frames=frames,
    )

    storyboard = env["storyboard"]
    repository = env["repository"]

    now = datetime.now(UTC)

    job = RenderJob(
        schema_version="1.0",
        job_id="job-interrupted",
        storyboard_id=storyboard.storyboard_id,
        storyboard_hash=storyboard_hash(storyboard),
        status=RenderStatus.PENDING,
        created_at=now,
        updated_at=now,
        output_path=str(env["root"] / "film.mp4"),
    )

    repository.create(job)

    def next_timestamp(current):
        return max(
            datetime.now(UTC),
            current.updated_at + timedelta(microseconds=1),
        )

    for status in (
        RenderStatus.VALIDATING,
        RenderStatus.RENDERING,
    ):
        updated = job.transition(
            status,
            updated_at=next_timestamp(job),
        )

        repository.update(job, updated)

        job = updated

    stored = {}
    render_seconds = {}

    for shot in storyboard.shots:
        if shot.shot_id == "shot-005":
            continue

        started = perf_counter()

        artifact = render_and_store(env, shot)

        render_seconds[shot.shot_id] = perf_counter() - started

        stored[shot.shot_id] = artifact

        if shot.shot_id == "shot-004":
            continue

        updated = job.record_artifact(
            artifact,
            updated_at=next_timestamp(job),
        )

        repository.update(job, updated)

        job = updated

    assert job.completed_shots == (
        "shot-001",
        "shot-002",
        "shot-003",
        "shot-006",
    )

    assert job.status == RenderStatus.RENDERING

    manifest = env["root"] / ".cache" / "jobs" / job.job_id / "manifest.json"

    original_manifest = manifest.read_bytes()

    corrupt = Path(stored["shot-002"].file_path)

    corrupt_size = corrupt.stat().st_size

    with corrupt.open("r+b") as stream:
        value = stream.read(1)
        stream.seek(0)
        stream.write(bytes([value[0] ^ 255]))

    assert corrupt.stat().st_size == corrupt_size

    changed_shot = storyboard.shots[2]

    changed_image = env["root"] / changed_shot.image_path

    with Image.open(changed_image) as source:
        changed = source.copy()

    changed.putpixel(
        (0, 0),
        (255, 255, 255),
    )

    changed.save(changed_image)

    previous_key = env["keys"]["shot-003"]

    env["keys"]["shot-003"] = build_cache_key(
        changed_shot,
        changed_image,
        None,
        profile=env["profile"],
        tools=media_tools["identity"],
    )

    assert previous_key != env["keys"]["shot-003"]

    env["repository"] = LocalJobManifestRepository(env["root"] / ".cache" / "jobs")

    env["cache"] = LocalArtifactCache(
        env["root"] / ".cache",
        media_tools["verifier"],
    )

    loaded = env["repository"].load(job.job_id)

    assert loaded == job

    started = perf_counter()

    result = reconcile(env, loaded)

    recovery_seconds = perf_counter() - started

    assert result.reusable_shot_ids == (
        "shot-001",
        "shot-004",
        "shot-006",
    )

    assert result.pending_shot_ids == (
        "shot-002",
        "shot-003",
        "shot-005",
    )

    assert result.reusable_frame_count == (frames * 3)

    assert result.previous_job_id == job.job_id

    assert manifest.read_bytes() == original_manifest

    assert env["repository"].load(job.job_id) == job

    assert not corrupt.exists()

    quarantined = list((env["root"] / ".cache" / "quarantine").iterdir())

    assert len(quarantined) == 1

    assert (quarantined[0] / "artifact.mkv").is_file()

    assert Path(stored["shot-003"].file_path).is_file()

    for artifact in result.reusable_artifacts:
        assert artifact.file_hash == hash_file(Path(artifact.file_path))

        assert artifact == stored[artifact.shot_id]

    assert not list(env["root"].rglob(".manifest-*.tmp"))

    assert not list(env["root"].rglob(".cache-stage-*"))

    assert not list(env["root"].rglob(".cached-verify-*"))

    return {
        "environment": env,
        "previous": loaded,
        "result": result,
        "manifest": manifest,
        "original_manifest": original_manifest,
        "recovery_seconds": recovery_seconds,
        "render_seconds": render_seconds,
        "frames_per_shot": frames,
        "quarantine_count": len(quarantined),
    }


def test_real_interrupted_job_recovery(
    tmp_path,
    media_tools,
):
    scenario = execute_recovery_scenario(
        tmp_path,
        media_tools,
    )

    result = scenario["result"]

    assert result.reusable_shot_count == 3

    assert result.pending_shot_count == 3

    assert result.total_shot_count == 6


def test_recovery_after_terminal_cancellation(
    tmp_path,
    media_tools,
):
    scenario = execute_recovery_scenario(
        tmp_path,
        media_tools,
    )

    env = scenario["environment"]

    previous = scenario["previous"]

    cancelled = previous.transition(
        RenderStatus.CANCELLED,
        updated_at=max(
            datetime.now(UTC),
            previous.updated_at,
        ),
    )

    env["repository"].update(
        previous,
        cancelled,
    )

    before = scenario["manifest"].read_bytes()

    result = reconcile(
        env,
        cancelled,
    )

    assert result.reusable_shot_ids == (scenario["result"].reusable_shot_ids)

    assert result.pending_shot_ids == (scenario["result"].pending_shot_ids)

    assert scenario["manifest"].read_bytes() == before


def test_real_recovery_pre_cancellation(
    tmp_path,
    media_tools,
):
    scenario = execute_recovery_scenario(
        tmp_path,
        media_tools,
    )

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        reconcile(
            scenario["environment"],
            scenario["previous"],
            cancel_event=event,
        )

    assert scenario["manifest"].read_bytes() == (scenario["original_manifest"])


def test_recovery_after_all_pending_shots_restored(
    tmp_path,
    media_tools,
):
    scenario = execute_recovery_scenario(
        tmp_path,
        media_tools,
    )

    env = scenario["environment"]

    result = scenario["result"]

    restored = []

    for shot in env["storyboard"].shots:
        if shot.shot_id not in result.pending_shot_ids:
            continue

        source = env["rendered"] / f"{shot.shot_id}.mkv"

        if source.exists():
            source.unlink()

        artifact = render_and_store(env, shot)

        restored.append(artifact.shot_id)

    assert tuple(restored) == (
        "shot-002",
        "shot-003",
        "shot-005",
    )

    complete = reconcile(
        env,
        scenario["previous"],
    )

    assert complete.all_shots_reusable

    assert complete.reusable_shot_count == 6

    assert complete.pending_shot_ids == ()

    assert complete.reusable_frame_count == 144

    assert scenario["manifest"].read_bytes() == (scenario["original_manifest"])
