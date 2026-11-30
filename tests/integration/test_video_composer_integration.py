"""Real FFmpeg integration tests for ordered video composition."""

import hashlib
import json
import wave
from fractions import Fraction
from threading import Event

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.audio_normalizer import (
    FFmpegAudioNormalizer,
)
from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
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
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import FFmpegShotRenderer
from ai_film_studio.infrastructure.video_composer import FFmpegVideoComposer
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def execute(runner, executable, arguments):

    result = runner.run(
        executable,
        arguments,
        timeout=120.0,
    )

    assert result.returncode == 0
    assert not result.stderr.strip()

    return result.stdout


def decoded_hashes(tools, runner, path):

    container = "matroska" if path.suffix.lower() == ".mkv" else "mov"

    raw = execute(
        runner,
        tools.ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            container,
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-sn",
            "-dn",
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "rawvideo",
            "-threads:v",
            "1",
            "-f",
            "framehash",
            "-hash",
            "sha256",
            "-",
        ],
    )

    return [
        line.rsplit(",", 1)[-1].strip().lower()
        for line in raw.splitlines()
        if line.strip() and not line.startswith("#")
    ]


@pytest.fixture(scope="module")
def environment(tmp_path_factory):

    root = tmp_path_factory.mktemp("video-composition-sources")

    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()

    probe = FFprobeAdapter(
        tools.ffprobe,
        runner,
    )

    decoder = FFmpegDecodeValidator(
        tools.ffmpeg,
        runner,
    )

    profile = OutputProfile()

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

    complete_verifier = FFmpegCompleteShotVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
        decoder,
    )

    shot_renderer = FFmpegCompleteShotRenderer(
        tools.ffmpeg,
        runner,
        video_renderer,
        audio_normalizer,
        complete_verifier,
    )

    verifier = FFmpegVideoCompositionVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
        decoder,
    )

    composer = FFmpegVideoComposer(
        tools.ffmpeg,
        runner,
        verifier,
    )

    definitions = [
        (
            "single",
            1,
            CameraMotion.STATIC,
            (180, 30, 40),
        ),
        (
            "two",
            2,
            CameraMotion.PAN_RIGHT,
            (30, 160, 60),
        ),
        (
            "fractional",
            13,
            CameraMotion.ZOOM_IN,
            (40, 60, 180),
        ),
        (
            "standard",
            24,
            CameraMotion.STATIC,
            (180, 130, 30),
        ),
        (
            "zoom-out",
            24,
            CameraMotion.ZOOM_OUT,
            (130, 40, 170),
        ),
        (
            "pan-left",
            48,
            CameraMotion.PAN_LEFT,
            (30, 160, 170),
        ),
    ]

    clips = {}
    reference_hashes = {}
    original_hashes = {}

    for index, (name, frames, motion, color) in enumerate(definitions):
        image_path = root / f"{name} image.png"
        audio_path = root / f"{name} audio.wav"
        output = root / f"{name} complete.mkv"

        width, height = (640, 360) if index % 2 == 0 else (360, 640)

        with Image.new("RGB", (width, height), color) as image:
            draw = ImageDraw.Draw(image)

            draw.rectangle(
                (
                    width // 8,
                    height // 8,
                    width // 3,
                    height // 3,
                ),
                fill=(245, 245, 245),
            )

            draw.ellipse(
                (
                    width // 3,
                    height // 3,
                    width * 2 // 3,
                    height * 2 // 3,
                ),
                fill=(15, 25, 35),
            )

            image.save(image_path)

        audio_source = None

        if index % 2 == 1:
            with wave.open(str(audio_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(24000)

                wav.writeframes(b"\xa0\x0f" * 1000)

            audio_source = audio_path

        shot = Shot(
            shot_id=name,
            image_path=image_path.name,
            audio_path=(audio_source.name if audio_source is not None else None),
            duration_frames=frames,
            camera_motion=motion,
        )

        rendered = shot_renderer.render(
            shot,
            image_path,
            audio_source,
            output,
            profile=profile,
        )

        assert rendered == output.resolve()

        clips[name] = CompositionClip(
            rendered,
            frames,
        )

        hashes = decoded_hashes(
            tools,
            runner,
            rendered,
        )

        assert len(hashes) == frames

        reference_hashes[name] = hashes
        original_hashes[name] = file_hash(rendered)

    yield {
        "root": root,
        "tools": tools,
        "runner": runner,
        "probe": probe,
        "decoder": decoder,
        "composer": composer,
        "verifier": verifier,
        "profile": profile,
        "clips": clips,
        "reference_hashes": reference_hashes,
        "original_hashes": original_hashes,
    }

    for name, clip in clips.items():
        assert file_hash(clip.path) == original_hashes[name]


def assert_clean(path):
    assert not list(path.parent.glob(".video-compose-*"))


def verify_independent_output(
    environment,
    output,
    sequence,
):

    env = environment

    expected_hashes = [digest for name in sequence for digest in env["reference_hashes"][name]]

    expected_frames = len(expected_hashes)

    metadata = env["probe"].inspect(
        output,
        count_frames=True,
    )

    assert "mp4" in metadata.format_names
    assert metadata.stream_count == 1
    assert len(metadata.video_streams) == 1
    assert not metadata.audio_streams

    video = metadata.video_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == Fraction(24)
    assert video.time_base == Fraction(1, 24000)
    assert video.counted_frame_count == expected_frames
    assert video.duration_ts == expected_frames * 1000

    raw = execute(
        env["runner"],
        env["tools"].ffprobe,
        [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-select_streams",
            "v:0",
            "-show_streams",
            "-show_packets",
            "-show_entries",
            ("stream=color_range,sample_aspect_ratio:packet=pts,dts,duration"),
            "-of",
            "json",
            "-i",
            str(output),
        ],
    )

    payload = json.loads(raw)

    stream = payload["streams"][0]
    packets = payload["packets"]

    assert stream["color_range"] == "tv"
    assert stream["sample_aspect_ratio"] == "1:1"

    assert len(packets) == expected_frames

    pts = sorted(int(packet["pts"]) for packet in packets)

    dts = [int(packet["dts"]) for packet in packets]

    assert pts == [index * 1000 for index in range(expected_frames)]

    assert all(current > previous for previous, current in zip(dts, dts[1:], strict=False))

    assert all(int(packet["duration"]) == 1000 for packet in packets)

    actual_hashes = decoded_hashes(
        env["tools"],
        env["runner"],
        output,
    )

    assert actual_hashes == expected_hashes


@pytest.mark.parametrize(
    "sequence",
    [
        ("single",),
        ("two",),
        ("fractional",),
        ("standard", "zoom-out", "standard"),
        ("single", "standard", "two", "zoom-out", "fractional"),
        ("fractional", "zoom-out", "two", "standard", "single"),
        ("fractional",) * 3,
        ("single",) * 24,
        ("single", "two", "fractional") * 8,
        ("single", "two", "fractional", "standard", "zoom-out", "pan-left"),
    ],
    ids=[
        "single-frame",
        "two-frames",
        "fractional-shot",
        "standard-sequence",
        "mixed-fractional",
        "reverse-order",
        "repeated-clip",
        "single-frame-stress",
        "fractional-repetition",
        "all-camera-motions",
    ],
)
def test_real_ordered_composition(
    environment,
    tmp_path,
    sequence,
):

    env = environment

    clips = tuple(env["clips"][name] for name in sequence)

    target = tmp_path / "composed film.mp4"

    result = env["composer"].compose(
        clips,
        target,
        profile=env["profile"],
    )

    assert result == target.resolve()
    assert result.is_file()
    assert result.stat().st_size > 0

    verify_independent_output(
        env,
        result,
        sequence,
    )

    for name in sequence:
        assert file_hash(env["clips"][name].path) == env["original_hashes"][name]

    assert_clean(target)


@pytest.mark.parametrize("offset", [-1, 1])
def test_wrong_expected_frame_count(
    environment,
    tmp_path,
    offset,
):

    env = environment

    source = env["clips"]["fractional"]

    clip = CompositionClip(
        source.path,
        source.frame_count + offset,
    )

    target = tmp_path / "invalid.mp4"

    with pytest.raises(MediaValidationError):
        env["composer"].compose(
            (clip,),
            target,
            profile=env["profile"],
        )

    assert not target.exists()
    assert_clean(target)


def test_corrupt_source(environment, tmp_path):

    source = tmp_path / "corrupt.mkv"
    source.write_bytes(b"This is not Matroska media.")

    target = tmp_path / "invalid.mp4"

    with pytest.raises(MediaValidationError):
        environment["composer"].compose(
            (CompositionClip(source, 24),),
            target,
            profile=environment["profile"],
        )

    assert not target.exists()
    assert_clean(target)


def test_missing_source(environment, tmp_path):

    source = tmp_path / "missing.mkv"
    target = tmp_path / "invalid.mp4"

    with pytest.raises(RenderError):
        environment["composer"].compose(
            (CompositionClip(source, 24),),
            target,
            profile=environment["profile"],
        )

    assert not target.exists()
    assert_clean(target)


def test_video_only_source_rejected(
    environment,
    tmp_path,
):

    env = environment

    source = env["clips"]["standard"].path
    video_only = tmp_path / "video-only.mkv"

    execute(
        env["runner"],
        env["tools"].ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "matroska",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
            "-an",
            "-f",
            "matroska",
            str(video_only),
        ],
    )

    target = tmp_path / "invalid.mp4"

    with pytest.raises(MediaValidationError):
        env["composer"].compose(
            (CompositionClip(video_only, 24),),
            target,
            profile=env["profile"],
        )

    assert not target.exists()
    assert_clean(target)


def test_existing_output_protected(
    environment,
    tmp_path,
):

    target = tmp_path / "existing.mp4"
    target.write_bytes(b"Existing protected file.")

    before = file_hash(target)

    with pytest.raises(OutputExistsError):
        environment["composer"].compose(
            (environment["clips"]["standard"],),
            target,
            profile=environment["profile"],
        )

    assert file_hash(target) == before
    assert_clean(target)


def test_cancelled_composition(
    environment,
    tmp_path,
):

    event = Event()
    event.set()

    target = tmp_path / "cancelled.mp4"

    with pytest.raises(ProcessCancelledError):
        environment["composer"].compose(
            (environment["clips"]["standard"],),
            target,
            profile=environment["profile"],
            cancel_event=event,
        )

    assert not target.exists()
    assert_clean(target)


def test_verifier_detects_wrong_shot_order(
    environment,
    tmp_path,
):

    env = environment

    first = env["clips"]["standard"]
    second = env["clips"]["zoom-out"]

    target = tmp_path / "ordered.mp4"

    env["composer"].compose(
        (first, second),
        target,
        profile=env["profile"],
    )

    before = file_hash(target)

    with pytest.raises(
        MediaValidationError,
        match="Decoded video content mismatch",
    ):
        env["verifier"].verify(
            (second, first),
            target,
            profile=env["profile"],
        )

    assert file_hash(target) == before
    assert_clean(target)
