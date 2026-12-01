"""Real local FFmpeg integration tests for render orchestration."""

import math
import struct
import wave
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.application.render_service import RenderService
from ai_film_studio.application.validator import StoryboardValidator
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import ProcessCancelledError
from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.domain.progress import ProgressKind
from ai_film_studio.domain.render_request import RenderRequest
from ai_film_studio.infrastructure.artifact_cache import LocalArtifactCache
from ai_film_studio.infrastructure.atomic_output_publisher import AtomicOutputPublisher
from ai_film_studio.infrastructure.audio_composer import FFmpegAudioComposer
from ai_film_studio.infrastructure.audio_composition_verifier import FFmpegAudioCompositionVerifier
from ai_film_studio.infrastructure.audio_normalizer import FFmpegAudioNormalizer
from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
from ai_film_studio.infrastructure.cache_keys import hash_file
from ai_film_studio.infrastructure.complete_shot_renderer import FFmpegCompleteShotRenderer
from ai_film_studio.infrastructure.complete_shot_verifier import FFmpegCompleteShotVerifier
from ai_film_studio.infrastructure.decode_validator import FFmpegDecodeValidator
from ai_film_studio.infrastructure.ffmpeg import FFmpegDiscovery
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.filesystem import LocalPathResolver
from ai_film_studio.infrastructure.final_media_composer import FFmpegFinalMediaComposer
from ai_film_studio.infrastructure.final_media_verifier import FFmpegFinalMediaVerifier
from ai_film_studio.infrastructure.image_validator import (
    PillowImageValidator as ProductionImageValidator,
)
from ai_film_studio.infrastructure.job_artifact_registrar import LocalJobArtifactRegistrar
from ai_film_studio.infrastructure.manifest import LocalJobManifestRepository
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.render_identity import LocalRenderIdentityFactory
from ai_film_studio.infrastructure.render_workspace import LocalRenderWorkspaceFactory
from ai_film_studio.infrastructure.shot_renderer import FFmpegShotRenderer
from ai_film_studio.infrastructure.video_composer import FFmpegVideoComposer
from ai_film_studio.infrastructure.video_composition_verifier import FFmpegVideoCompositionVerifier


@pytest.fixture(scope="module")
def executables():
    return FFmpegDiscovery().discover()


def make_image(path, index):
    image = Image.new(
        "RGB",
        (640, 360),
        (
            30 + index * 30,
            70 + index * 20,
            120 + index * 10,
        ),
    )

    draw = ImageDraw.Draw(image)

    draw.rectangle(
        (
            40 + index * 10,
            50,
            280 + index * 10,
            250,
        ),
        fill=(220, 180, 90),
        outline=(255, 255, 255),
        width=3,
    )

    draw.text(
        (30, 300),
        f"ORCHESTRATION SHOT {index}",
        fill=(255, 255, 255),
    )

    image.save(path)


def make_audio(path, *, seconds=0.5):
    sample_rate = 48000

    samples = bytearray()

    for index in range(int(sample_rate * seconds)):
        value = int(5000 * math.sin(2 * math.pi * 440 * index / sample_rate))

        samples.extend(struct.pack("<h", value))

    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        stream.writeframes(samples)


def prepare_project(
    root,
    executables,
    *,
    frames=24,
    shot_count=3,
):
    root = root.resolve()

    root.mkdir(parents=True, exist_ok=True)

    assets = root / "assets"
    output = root / "output"
    cache_root = root / ".cache"
    jobs = cache_root / "jobs"

    for directory in (assets, output, jobs):
        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    motions = (
        "static",
        "zoom_in",
        "pan_left",
        "zoom_out",
        "pan_right",
        "static",
    )

    shots = []

    for index in range(1, shot_count + 1):
        image_name = f"shot-{index:03d}.png"

        make_image(
            assets / image_name,
            index,
        )

        audio_path = None

        if index == 2:
            audio_name = f"shot-{index:03d}.wav"

            make_audio(
                assets / audio_name,
                seconds=min(0.5, frames / 24),
            )

            audio_path = f"assets/{audio_name}"

        shots.append(
            Shot(
                shot_id=f"shot-{index:03d}",
                image_path=f"assets/{image_name}",
                audio_path=audio_path,
                duration_frames=frames,
                camera_motion=motions[(index - 1) % len(motions)],
            )
        )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="orchestration-integration",
        title="Real RenderService Integration",
        shots=tuple(shots),
    )

    runner = ProcessRunner()

    probe = FFprobeAdapter(
        executables.ffprobe,
        runner,
        timeout=120,
    )

    decoder = FFmpegDecodeValidator(
        executables.ffmpeg,
        runner,
        timeout=120,
    )

    images = ProductionImageValidator()
    audio_validator = WaveAudioValidator()

    paths = LocalPathResolver(
        root,
        assets,
        output,
    )

    validator = StoryboardValidator(
        paths,
        images,
        audio_validator,
    )

    shot_verifier = FFmpegCompleteShotVerifier(
        executables.ffmpeg,
        executables.ffprobe,
        runner,
        probe,
        decoder,
    )

    shot_video = FFmpegShotRenderer(
        executables.ffmpeg,
        runner,
        probe,
        decoder,
    )

    shot_audio = FFmpegAudioNormalizer(
        executables.ffmpeg,
        runner,
        probe,
        decoder,
        audio_validator,
    )

    renderer = FFmpegCompleteShotRenderer(
        executables.ffmpeg,
        runner,
        shot_video,
        shot_audio,
        shot_verifier,
    )

    video_verifier = FFmpegVideoCompositionVerifier(
        executables.ffmpeg,
        executables.ffprobe,
        runner,
        probe,
        decoder,
    )

    audio_verifier = FFmpegAudioCompositionVerifier(
        executables.ffmpeg,
        executables.ffprobe,
        runner,
        probe,
    )

    video = FFmpegVideoComposer(
        executables.ffmpeg,
        runner,
        video_verifier,
    )

    audio = FFmpegAudioComposer(
        executables.ffmpeg,
        runner,
        probe,
        audio_verifier,
    )

    final_verifier = FFmpegFinalMediaVerifier(
        executables.ffprobe,
        runner,
        probe,
        decoder,
        video_verifier,
        audio_verifier,
    )

    publisher = AtomicOutputPublisher()

    final = FFmpegFinalMediaComposer(
        executables.ffmpeg,
        runner,
        final_verifier,
        publisher,
    )

    cache = LocalArtifactCache(
        cache_root,
        shot_verifier,
    )

    repository = LocalJobManifestRepository(jobs)

    service = RenderService(
        path_resolver=paths,
        output_publisher=publisher,
        storyboard_validator=validator,
        image_validator=images,
        audio_validator=audio_validator,
        identity_factory=LocalRenderIdentityFactory(
            executables,
            runner,
        ),
        workspace_factory=LocalRenderWorkspaceFactory(jobs),
        manifest_repository=repository,
        artifact_cache=cache,
        artifact_registrar=LocalJobArtifactRegistrar(shot_verifier),
        shot_renderer=renderer,
        video_composer=video,
        audio_composer=audio,
        final_composer=final,
    )

    return {
        "root": root,
        "assets": assets,
        "output": output,
        "cache_root": cache_root,
        "jobs": jobs,
        "cache": cache,
        "repository": repository,
        "renderer": renderer,
        "probe": probe,
        "decoder": decoder,
        "video_verifier": video_verifier,
        "audio_verifier": audio_verifier,
        "storyboard": storyboard,
        "service": service,
    }


@pytest.fixture
def env(tmp_path, executables):
    return prepare_project(
        tmp_path,
        executables,
    )


def render_film(
    env,
    filename,
    *,
    use_cache=True,
    previous_job_id=None,
    observer=None,
    cancel_event=None,
):
    request = RenderRequest(
        storyboard=env["storyboard"],
        output_path=filename,
        use_cache=use_cache,
        previous_job_id=previous_job_id,
    )

    return env["service"].render(
        request,
        observer=observer,
        cancel_event=cancel_event,
    )


def verify_result(env, result):
    output = Path(result.output_path)

    assert output.is_file()

    assert result.job.status == (RenderStatus.COMPLETED)

    assert result.total_frames == (env["storyboard"].total_frames)

    assert env["repository"].load(result.job.job_id) == result.job

    metadata = env["probe"].inspect(
        output,
        count_frames=True,
    )

    assert metadata.stream_count == 2

    video = metadata.video_streams[0]
    audio = metadata.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == 24

    assert video.counted_frame_count == (result.total_frames)

    assert audio.codec_name == "aac"
    assert audio.sample_rate == 48000
    assert audio.channels == 2

    env["decoder"].validate(output)

    assert not (env["jobs"] / result.job.job_id / "workspace").exists()

    for artifact in result.job.artifacts:
        artifact_path = Path(artifact.file_path)

        assert artifact_path.is_file()

        assert hash_file(artifact_path) == (artifact.file_hash)


def test_real_cold_warm_and_changed_asset(env):
    events = []

    with patch.object(
        env["renderer"],
        "render",
        wraps=env["renderer"].render,
    ) as renderer:
        cold = render_film(
            env,
            "cold.mp4",
            observer=events.append,
        )

        assert renderer.call_count == 3

        verify_result(env, cold)

        assert cold.cache_hits == 0
        assert cold.rendered_shots == 3

        assert [
            event.completed_frames for event in events if event.kind == ProgressKind.SHOT_RENDERED
        ] == [24, 48, 72]

        manifest = env["jobs"] / cold.job.job_id / "manifest.json"

        manifest_before = manifest.read_bytes()

        renderer.reset_mock()

        warm = render_film(
            env,
            "warm.mp4",
            previous_job_id=cold.job.job_id,
        )

        renderer.assert_not_called()

        verify_result(env, warm)

        assert warm.cache_hits == 3
        assert warm.rendered_shots == 0
        assert warm.job.job_id != cold.job.job_id

        assert manifest.read_bytes() == (manifest_before)

        assert [artifact.cache_key for artifact in cold.job.artifacts] == [
            artifact.cache_key for artifact in warm.job.artifacts
        ]

        # Change exactly one source image.
        image_path = env["assets"] / "shot-002.png"

        with Image.open(image_path) as source:
            changed = source.copy()

        changed.putpixel(
            (0, 0),
            (255, 0, 255),
        )

        changed.save(image_path)

        renderer.reset_mock()

        updated = render_film(
            env,
            "changed.mp4",
            previous_job_id=warm.job.job_id,
        )

        verify_result(env, updated)

        assert updated.cache_hits == 2
        assert updated.rendered_shots == 1
        assert renderer.call_count == 1

        assert renderer.call_args.args[0].shot_id == "shot-002"

        old_keys = {artifact.shot_id: artifact.cache_key for artifact in warm.job.artifacts}

        new_keys = {artifact.shot_id: artifact.cache_key for artifact in updated.job.artifacts}

        assert {shot_id for shot_id in old_keys if old_keys[shot_id] != new_keys[shot_id]} == {
            "shot-002"
        }


def test_real_corrupted_cache_regeneration(env):
    first = render_film(env, "initial.mp4")

    verify_result(env, first)

    artifact = first.job.artifacts[1]

    cache_path = Path(artifact.file_path)

    with cache_path.open("r+b") as stream:
        first_byte = stream.read(1)
        assert first_byte

        stream.seek(0)
        stream.write(bytes([first_byte[0] ^ 0xFF]))

    assert hash_file(cache_path) != (artifact.file_hash)

    with patch.object(
        env["renderer"],
        "render",
        wraps=env["renderer"].render,
    ) as renderer:
        recovered = render_film(
            env,
            "recovered.mp4",
            previous_job_id=first.job.job_id,
        )

        assert renderer.call_count == 1

        assert renderer.call_args.args[0].shot_id == artifact.shot_id

    verify_result(env, recovered)

    assert recovered.cache_hits == 2
    assert recovered.rendered_shots == 1

    quarantine = env["cache_root"] / "quarantine"

    assert quarantine.is_dir()
    assert len(list(quarantine.iterdir())) == 1


def test_real_no_cache_preserves_job_owned_artifacts(env):
    with (
        patch.object(
            env["cache"],
            "lookup",
            side_effect=AssertionError("Shared cache lookup is forbidden."),
        ) as lookup,
        patch.object(
            env["cache"],
            "store",
            side_effect=AssertionError("Shared cache store is forbidden."),
        ) as store,
    ):
        result = render_film(
            env,
            "no-cache.mp4",
            use_cache=False,
        )

        lookup.assert_not_called()
        store.assert_not_called()

    verify_result(env, result)

    assert result.cache_hits == 0
    assert result.rendered_shots == 3

    directory = env["jobs"] / result.job.job_id / "artifacts"

    assert len(list(directory.glob("*.mkv"))) == 3

    assert all(Path(artifact.file_path).parent == directory for artifact in result.job.artifacts)


def test_real_cancellation_and_resume(env):
    event = Event()
    events = []

    def observer(progress):
        events.append(progress)

        if progress.kind == ProgressKind.SHOT_RENDERED:
            event.set()

    with pytest.raises(ProcessCancelledError):
        render_film(
            env,
            "interrupted.mp4",
            observer=observer,
            cancel_event=event,
        )

    assert not (env["output"] / "interrupted.mp4").exists()

    manifests = list(env["jobs"].glob("*/manifest.json"))

    assert len(manifests) == 1

    manifest = manifests[0]

    previous = env["repository"].load(manifest.parent.name)

    assert previous is not None

    assert previous.status == (RenderStatus.CANCELLED)

    assert previous.completed_shots == ("shot-001",)

    assert Path(previous.artifacts[0].file_path).is_file()

    manifest_before = manifest.read_bytes()

    assert events[-1].status == (RenderStatus.CANCELLED)

    with patch.object(
        env["renderer"],
        "render",
        wraps=env["renderer"].render,
    ) as renderer:
        recovered = render_film(
            env,
            "resumed.mp4",
            previous_job_id=previous.job_id,
        )

        assert renderer.call_count == 2

    verify_result(env, recovered)

    assert recovered.cache_hits == 1
    assert recovered.rendered_shots == 2

    assert recovered.job.job_id != (previous.job_id)

    assert manifest.read_bytes() == (manifest_before)
