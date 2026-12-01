"""Real FFmpeg integration tests for persistent artifact caching."""

import hashlib
import json
import wave
from pathlib import Path
from threading import Event

import pytest
from PIL import Image

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
)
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
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
)
from ai_film_studio.infrastructure.ffprobe import (
    FFprobeAdapter,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessRunner,
)
from ai_film_studio.infrastructure.shot_renderer import (
    FFmpegShotRenderer,
)


@pytest.fixture(scope="module")
def media_tools():

    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()

    identity = inspect_tool_identity(
        tools,
        runner,
    )

    probe = FFprobeAdapter(
        tools.ffprobe,
        runner,
    )

    decoder = FFmpegDecodeValidator(
        tools.ffmpeg,
        runner,
    )

    verifier = FFmpegCompleteShotVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
        decoder,
    )

    video_renderer = FFmpegShotRenderer(
        tools.ffmpeg,
        runner,
        probe,
        decoder,
    )

    audio_normalizer = FFmpegAudioNormalizer(
        tools.ffmpeg,
        runner,
        probe,
        decoder,
        WaveAudioValidator(),
    )

    renderer = FFmpegCompleteShotRenderer(
        tools.ffmpeg,
        runner,
        video_renderer,
        audio_normalizer,
        verifier,
    )

    return {
        "identity": identity,
        "verifier": verifier,
        "renderer": renderer,
    }


def prepare(
    root,
    media_tools,
    *,
    frames=24,
    motion="static",
    has_audio=False,
):

    root.mkdir(
        parents=True,
        exist_ok=True,
    )

    image = root / "source.png"

    Image.new(
        "RGB",
        (640, 360),
        (70, 120, 180),
    ).save(image)

    audio = None

    if has_audio:
        audio = root / "source.wav"

        with wave.open(str(audio), "wb") as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(48000)

            stream.writeframes(b"\x10\x00\x20\x00" * 2000)

    shot = Shot(
        shot_id="shot-001",
        image_path="assets/source.png",
        audio_path=("assets/source.wav" if has_audio else None),
        duration_frames=frames,
        camera_motion=motion,
    )

    profile = OutputProfile()

    key = build_cache_key(
        shot,
        image,
        audio,
        profile=profile,
        tools=media_tools["identity"],
    )

    source = root / "complete.mkv"

    media_tools["renderer"].render(
        shot,
        image,
        audio,
        source,
        profile=profile,
    )

    cache = LocalArtifactCache(
        root / "cache",
        media_tools["verifier"],
    )

    parameters = {
        "shot_id": shot.shot_id,
        "expected_frames": frames,
        "profile": profile,
        "renderer_version": RENDERER_VERSION,
        "ffmpeg_version": (media_tools["identity"].ffmpeg_version),
    }

    return cache, key, source, parameters


@pytest.mark.parametrize(
    ("frames", "motion", "has_audio"),
    [
        (1, "static", False),
        (2, "zoom_in", False),
        (13, "pan_left", True),
        (24, "static", True),
        (48, "zoom_out", False),
        (24, "pan_right", True),
    ],
)
def test_real_cache_round_trip(
    tmp_path,
    media_tools,
    frames,
    motion,
    has_audio,
):

    cache, key, source, parameters = prepare(
        tmp_path.resolve(),
        media_tools,
        frames=frames,
        motion=motion,
        has_audio=has_audio,
    )

    assert cache.lookup(key, **parameters) is None

    stored = cache.store(source, key, **parameters)

    assert cache.lookup(key, **parameters) == stored

    assert stored.frame_count == frames

    assert hash_file(Path(stored.file_path)) == hash_file(source)

    assert stored.file_hash == hash_file(source)


def test_real_cross_shot_persistent_reuse(tmp_path, media_tools):

    root = tmp_path.resolve()

    cache, key, source, parameters = prepare(
        root,
        media_tools,
        frames=24,
        motion="zoom_in",
    )

    first = cache.store(source, key, **parameters)

    source.unlink()

    reopened = LocalArtifactCache(
        root / "cache",
        media_tools["verifier"],
    )

    second = reopened.lookup(
        key,
        **{
            **parameters,
            "shot_id": "shot-002",
        },
    )

    assert second is not None
    assert second.shot_id == "shot-002"
    assert second.file_hash == first.file_hash
    assert second.file_path == first.file_path

    assert Path(second.file_path).is_file()


def test_real_corruption_recovery(tmp_path, media_tools):

    root = tmp_path.resolve()

    cache, key, source, parameters = prepare(
        root,
        media_tools,
    )

    source_hash = hash_file(source)

    first = cache.store(source, key, **parameters)

    artifact = Path(first.file_path)

    with artifact.open("r+b") as stream:
        first_byte = stream.read(1)

        stream.seek(0)

        stream.write(bytes([first_byte[0] ^ 255]))

    assert cache.lookup(key, **parameters) is None

    assert not artifact.exists()

    quarantined = list((root / "cache" / "quarantine").iterdir())

    assert len(quarantined) == 1

    second = cache.store(source, key, **parameters)

    assert second.file_hash == source_hash

    assert cache.lookup(key, **parameters) == second

    assert hash_file(source) == source_hash


def test_real_invalid_media_with_matching_hash(tmp_path, media_tools):

    cache, key, source, parameters = prepare(
        tmp_path.resolve(),
        media_tools,
    )

    stored = cache.store(source, key, **parameters)

    artifact = Path(stored.file_path)

    invalid = b"not a valid Matroska file"

    artifact.write_bytes(invalid)

    metadata_path = artifact.parent / "metadata.json"

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    metadata["file_hash"] = hashlib.sha256(invalid).hexdigest()

    metadata["file_size_bytes"] = len(invalid)

    metadata_path.write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )

    with pytest.raises(MediaValidationError):
        cache.lookup(key, **parameters)

    assert artifact.read_bytes() == invalid


@pytest.mark.parametrize(
    "wrong_frames",
    [23, 25],
)
def test_real_standalone_wrong_frame_budget(tmp_path, media_tools, wrong_frames):

    _, _, source, parameters = prepare(
        tmp_path.resolve(),
        media_tools,
    )

    with pytest.raises(MediaValidationError):
        media_tools["verifier"].validate_cached(
            source,
            expected_frames=wrong_frames,
            profile=parameters["profile"],
        )


def test_real_cache_cancellation(tmp_path, media_tools):

    cache, key, source, parameters = prepare(
        tmp_path.resolve(),
        media_tools,
    )

    stored = cache.store(source, key, **parameters)

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        cache.lookup(
            key,
            **parameters,
            cancel_event=event,
        )

    assert Path(stored.file_path).is_file()

    assert cache.lookup(key, **parameters) == stored
