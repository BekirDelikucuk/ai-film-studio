"""Real FFmpeg integration tests for final audiovisual media."""

import hashlib
import math
import sys
import wave
from array import array
from threading import Event

import pytest
from PIL import Image

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
)
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)
from ai_film_studio.infrastructure.audio_composer import (
    FFmpegAudioComposer,
)
from ai_film_studio.infrastructure.audio_composition_verifier import (
    FFmpegAudioCompositionVerifier,
)
from ai_film_studio.infrastructure.audio_normalizer import (
    FFmpegAudioNormalizer,
)
from ai_film_studio.infrastructure.audio_validator import (
    WaveAudioValidator,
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
from ai_film_studio.infrastructure.final_media_composer import (
    FFmpegFinalMediaComposer,
)
from ai_film_studio.infrastructure.final_media_verifier import (
    FFmpegFinalMediaVerifier,
)
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import (
    FFmpegShotRenderer,
)
from ai_film_studio.infrastructure.video_composer import (
    FFmpegVideoComposer,
)
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)


def file_hash(path):

    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write_signal(path, samples, offset=0):

    pcm = array("h")

    for index in range(offset, offset + samples):
        time = index / 48000

        pcm.append(int(10000 * math.sin(2 * math.pi * 431 * time)))

        pcm.append(int(7000 * math.sin(2 * math.pi * 719 * time)))

    if sys.byteorder != "little":
        pcm.byteswap()

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(2)
        audio.setsampwidth(2)
        audio.setframerate(48000)
        audio.writeframes(pcm.tobytes())


def read_pcm(path, expected_samples):

    with wave.open(str(path), "rb") as audio:
        assert audio.getcomptype() == "NONE"
        assert audio.getframerate() == 48000
        assert audio.getnchannels() == 2
        assert audio.getsampwidth() == 2
        assert audio.getnframes() == expected_samples

        data = audio.readframes(expected_samples)

        assert len(data) == expected_samples * 4
        assert not audio.readframes(1)

    return data


@pytest.fixture(scope="module")
def environment(tmp_path_factory):

    root = tmp_path_factory.mktemp("final-media-integration").resolve()

    tools = FFmpegDiscovery().discover()

    runner = ProcessRunner()

    probe = FFprobeAdapter(
        tools.ffprobe,
        runner,
        timeout=120.0,
    )

    decoder = FFmpegDecodeValidator(
        tools.ffmpeg,
        runner,
    )

    profile = OutputProfile()

    shot_renderer = FFmpegShotRenderer(
        tools.ffmpeg,
        runner,
        probe,
        decoder,
    )

    normalizer = FFmpegAudioNormalizer(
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

    complete_renderer = FFmpegCompleteShotRenderer(
        tools.ffmpeg,
        runner,
        shot_renderer,
        normalizer,
        complete_verifier,
    )

    video_validator = FFmpegVideoCompositionVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
        decoder,
    )

    audio_validator = FFmpegAudioCompositionVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
    )

    video_composer = FFmpegVideoComposer(
        tools.ffmpeg,
        runner,
        video_validator,
    )

    audio_composer = FFmpegAudioComposer(
        tools.ffmpeg,
        runner,
        probe,
        audio_validator,
    )

    final_verifier = FFmpegFinalMediaVerifier(
        tools.ffprobe,
        runner,
        probe,
        decoder,
        video_validator,
        audio_validator,
    )

    final_composer = FFmpegFinalMediaComposer(
        tools.ffmpeg,
        runner,
        final_verifier,
        AtomicOutputPublisher(),
    )

    definitions = (
        ("single", 1, 0, (90, 110, 150)),
        ("two", 2, 0, (130, 90, 100)),
        ("fractional", 13, 0, (100, 140, 90)),
        ("long-a", 240, 0, (40, 80, 150)),
        ("long-b", 240, 480000, (140, 60, 40)),
        ("long-c", 240, 960000, (40, 130, 80)),
    )

    clips = {}

    for name, frames, offset, color in definitions:
        image = root / f"{name}.png"
        audio = root / f"{name}.wav"
        target = root / f"{name}.mkv"

        Image.new(
            "RGB",
            (960, 540),
            color,
        ).save(image)

        write_signal(
            audio,
            frames * 2000,
            offset,
        )

        shot = Shot(
            shot_id=name,
            image_path=image.name,
            audio_path=audio.name,
            duration_frames=frames,
            camera_motion="static",
        )

        result = complete_renderer.render(
            shot,
            image,
            audio,
            target,
            profile=profile,
        )

        assert result == target

        clips[name] = CompositionClip(
            target,
            frames,
        )

    return {
        "root": root,
        "tools": tools,
        "runner": runner,
        "probe": probe,
        "profile": profile,
        "clips": clips,
        "video_validator": video_validator,
        "audio_validator": audio_validator,
        "video_composer": video_composer,
        "audio_composer": audio_composer,
        "final_verifier": final_verifier,
        "final_composer": final_composer,
    }


def decode_audio(env, source, destination):

    result = env["runner"].run(
        env["tools"].ffmpeg,
        [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-err_detect",
            "explode",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-c:a",
            "pcm_s16le",
            "-vn",
            "-sn",
            "-dn",
            "-f",
            "wav",
            str(destination),
        ],
        timeout=120.0,
    )

    assert result.returncode == 0
    assert not result.stderr.strip()


def compose_tracks(env, names, workspace):

    workspace.mkdir()

    clips = tuple(env["clips"][name] for name in names)

    frames = sum(clip.frame_count for clip in clips)

    hashes = {clip.path: file_hash(clip.path) for clip in clips}

    video = workspace / "video.mp4"
    audio = workspace / "audio.mp4"

    env["video_composer"].compose(
        clips,
        video,
        profile=env["profile"],
    )

    env["audio_composer"].compose(
        clips,
        audio,
        profile=env["profile"],
    )

    assert all(file_hash(path) == digest for path, digest in hashes.items())

    return video, audio, frames


def compose_final(
    env,
    video,
    audio,
    target,
    frames,
    *,
    overwrite=False,
    cancel_event=None,
):

    return env["final_composer"].compose(
        video,
        audio,
        target,
        expected_frames=frames,
        profile=env["profile"],
        overwrite=overwrite,
        cancel_event=cancel_event,
    )


def assert_final_profile(env, path, frames):

    metadata = env["probe"].inspect(
        path,
        count_frames=True,
    )

    assert "mp4" in metadata.format_names
    assert metadata.stream_count == 2

    assert len(metadata.video_streams) == 1
    assert len(metadata.audio_streams) == 1

    video = metadata.video_streams[0]
    audio = metadata.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == 24
    assert video.counted_frame_count == frames
    assert video.duration_ts == frames * 1000
    assert video.start_time == 0

    assert audio.codec_name == "aac"
    assert audio.sample_rate == 48000
    assert audio.channels == 2
    assert audio.channel_layout == "stereo"
    assert audio.duration_ts == frames * 2000
    assert audio.start_time == 0

    assert video.duration_ts * video.time_base == audio.duration_ts * audio.time_base


def assert_cleanup(workspace):

    for pattern in (
        ".final-compose-*",
        ".audio-verify-*",
        ".audio-compose-*",
        ".video-compose-*",
    ):
        assert not list(workspace.rglob(pattern))


@pytest.mark.parametrize(
    ("name", "sequence"),
    [
        ("single", ("single",)),
        ("two", ("two",)),
        ("fractional", ("fractional",)),
        ("mixed", ("single", "two", "fractional")),
    ],
)
def test_real_final_composition(environment, tmp_path, name, sequence):

    env = environment

    workspace = tmp_path.resolve() / name

    video, audio, frames = compose_tracks(
        env,
        sequence,
        workspace,
    )

    source_hashes = (
        file_hash(video),
        file_hash(audio),
    )

    target = workspace / "final.mp4"

    assert (
        compose_final(
            env,
            video,
            audio,
            target,
            frames,
        )
        == target
    )

    assert_final_profile(
        env,
        target,
        frames,
    )

    source_wav = workspace / "source-decoded.wav"
    final_wav = workspace / "final-decoded.wav"

    decode_audio(env, audio, source_wav)
    decode_audio(env, target, final_wav)

    assert read_pcm(
        source_wav,
        frames * 2000,
    ) == read_pcm(
        final_wav,
        frames * 2000,
    )

    assert source_hashes == (
        file_hash(video),
        file_hash(audio),
    )

    assert_cleanup(workspace)


def test_continuous_audio_across_shot_boundaries(environment, tmp_path):

    env = environment

    workspace = tmp_path.resolve() / "continuous-audio"

    video, audio, frames = compose_tracks(
        env,
        ("long-a", "long-b", "long-c"),
        workspace,
    )

    assert frames == 720

    source_hashes = (
        file_hash(video),
        file_hash(audio),
    )

    target = workspace / "continuous-audio-30s.mp4"

    compose_final(
        env,
        video,
        audio,
        target,
        frames,
    )

    assert_final_profile(env, target, frames)

    source_wav = workspace / "source-decoded.wav"
    final_wav = workspace / "final-decoded.wav"

    decode_audio(env, audio, source_wav)
    decode_audio(env, target, final_wav)

    sample_count = 1440000

    source_pcm = read_pcm(
        source_wav,
        sample_count,
    )

    final_pcm = read_pcm(
        final_wav,
        sample_count,
    )

    assert source_pcm == final_pcm

    pcm = array("h")
    pcm.frombytes(final_pcm)

    if sys.byteorder != "little":
        pcm.byteswap()

    minimum_rms = float("inf")

    # Every 100 ms must contain a strong signal
    # in both channels, including shot boundaries.
    window_samples = 4800

    for start in range(
        0,
        sample_count,
        window_samples,
    ):
        for channel in (0, 1):
            channel_data = pcm[start * 2 + channel : (start + window_samples) * 2 : 2]

            rms = math.sqrt(sum(value * value for value in channel_data) / len(channel_data))

            minimum_rms = min(
                minimum_rms,
                rms,
            )

            assert rms > 1000, (
                f"Unexpected low audio energy at {start / 48000:.3f}s, channel {channel}"
            )

    # Inspect additional 20 ms windows centered
    # directly on both shot transitions.
    for boundary in (480000, 960000):
        for channel in (0, 1):
            values = pcm[(boundary - 480) * 2 + channel : (boundary + 480) * 2 : 2]

            rms = math.sqrt(sum(value * value for value in values) / len(values))

            assert rms > 1000

    assert source_hashes == (
        file_hash(video),
        file_hash(audio),
    )

    assert_cleanup(workspace)

    print("\nCONTINUOUS AUDIO ACCEPTANCE")
    print("DURATION: 30 seconds")
    print("DECODED SAMPLES: 1440000 per channel")
    print("PCM REFERENCE EQUALITY: True")
    print("AUDIO WINDOWS: 300")
    print("CHANNEL WINDOW CHECKS: 600")
    print("SHOT BOUNDARIES VERIFIED: 2")
    print("MINIMUM RMS:", round(minimum_rms, 3))
    print("PLAYBACK FILE:", target)


@pytest.fixture
def short_tracks(environment, tmp_path):

    env = environment

    workspace = tmp_path.resolve() / "short-tracks"

    video, audio, frames = compose_tracks(
        env,
        ("fractional",),
        workspace,
    )

    return video, audio, frames, workspace


def test_real_unauthorized_overwrite(environment, short_tracks):

    env = environment

    video, audio, frames, workspace = short_tracks

    target = workspace / "final.mp4"

    compose_final(env, video, audio, target, frames)

    digest = file_hash(target)

    with pytest.raises(OutputExistsError):
        compose_final(env, video, audio, target, frames)

    assert file_hash(target) == digest
    assert_cleanup(workspace)


def test_real_authorized_overwrite(environment, short_tracks):

    env = environment

    video, audio, frames, workspace = short_tracks

    target = workspace / "final.mp4"

    target.write_bytes(b"previous-output")

    compose_final(
        env,
        video,
        audio,
        target,
        frames,
        overwrite=True,
    )

    assert_final_profile(env, target, frames)
    assert_cleanup(workspace)


@pytest.mark.parametrize("difference", [-1, 1])
def test_invalid_budget_preserves_existing_output(environment, short_tracks, difference):

    env = environment

    video, audio, frames, workspace = short_tracks

    target = workspace / "final.mp4"

    target.write_bytes(b"previous-output")

    with pytest.raises(MediaValidationError):
        compose_final(
            env,
            video,
            audio,
            target,
            frames + difference,
            overwrite=True,
        )

    assert target.read_bytes() == b"previous-output"
    assert_cleanup(workspace)


def test_cancelled_composition_preserves_output(environment, short_tracks):

    env = environment

    video, audio, frames, workspace = short_tracks

    target = workspace / "final.mp4"

    target.write_bytes(b"previous-output")

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        compose_final(
            env,
            video,
            audio,
            target,
            frames,
            overwrite=True,
            cancel_event=event,
        )

    assert target.read_bytes() == b"previous-output"
    assert_cleanup(workspace)


def test_public_video_track_rejects_wrong_budget(environment, short_tracks):

    env = environment

    video, _, frames, _ = short_tracks

    with pytest.raises(MediaValidationError):
        env["video_validator"].validate_track(
            video,
            expected_frames=frames + 1,
            profile=env["profile"],
        )


def test_public_audio_track_rejects_wrong_budget(environment, short_tracks):

    env = environment

    _, audio, frames, _ = short_tracks

    with pytest.raises(MediaValidationError):
        env["audio_validator"].validate_track(
            audio,
            expected_samples=(frames + 1) * 2000,
            profile=env["profile"],
        )
