"""Real FFmpeg integration tests for complete audiovisual shots."""

import hashlib
import wave
from fractions import Fraction
from pathlib import Path
from struct import pack
from threading import Event

import pytest
from PIL import Image, ImageDraw

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.errors import (
    AssetValidationError,
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile, Shot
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
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.shot_renderer import FFmpegShotRenderer

PROFILE = OutputProfile()
MOTIONS = list(CameraMotion)


def file_hash(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def create_image(
    path: Path,
    *,
    variant: bool = False,
) -> None:

    image = Image.new(
        "RGB",
        (640, 360),
        (20, 30, 40) if not variant else (80, 10, 20),
    )

    draw = ImageDraw.Draw(image)

    draw.rectangle(
        (40, 40, 200, 160),
        fill=(200, 80, 30),
    )

    draw.ellipse(
        (240, 100, 400, 260),
        fill=(230, 230, 230),
    )

    draw.rectangle(
        (460, 180, 600, 320),
        fill=(30, 180, 100),
    )

    image.save(path)


def create_audio(
    path: Path,
    *,
    samples: int,
    rate: int = 48000,
    channels: int = 2,
    value: int = 4000,
) -> bytes:

    frame = pack("<h", value) if channels == 1 else pack("<hh", value, -value)

    data = frame * samples

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(data)

    return data


@pytest.fixture
def components():

    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()

    probe = FFprobeAdapter(tools.ffprobe, runner)

    decoder = FFmpegDecodeValidator(tools.ffmpeg, runner)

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

    verifier = FFmpegCompleteShotVerifier(
        tools.ffmpeg,
        tools.ffprobe,
        runner,
        probe,
        decoder,
    )

    renderer = FFmpegCompleteShotRenderer(
        tools.ffmpeg,
        runner,
        video,
        audio,
        verifier,
    )

    return {
        "tools": tools,
        "runner": runner,
        "probe": probe,
        "decoder": decoder,
        "video": video,
        "audio": audio,
        "verifier": verifier,
        "renderer": renderer,
    }


def make_shot(
    frames: int,
    motion: CameraMotion,
    audio: Path | None,
) -> Shot:

    return Shot(
        shot_id="integration-shot",
        image_path="image.png",
        audio_path=audio.name if audio else None,
        duration_frames=frames,
        camera_motion=motion,
    )


def assert_clean(path: Path) -> None:

    assert not list(path.glob(".complete-shot-*"))
    assert not list(path.glob(".complete-verify-*"))
    assert not list(path.glob(".shot-render-*"))
    assert not list(path.glob(".audio-normalize-*"))


def extract_pcm(
    components,
    source: Path,
    target: Path,
    expected_samples: int,
) -> bytes:

    result = components["runner"].run(
        components["tools"].ffmpeg,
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
            "0:a:0",
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            str(target),
        ],
        timeout=30,
    )

    assert not result.stderr.strip()

    with wave.open(str(target), "rb") as audio:
        assert audio.getnchannels() == 2
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 48000
        assert audio.getnframes() == expected_samples

        data = audio.readframes(expected_samples)

    assert len(data) == expected_samples * 4

    return data


def render_and_verify(
    components,
    tmp_path: Path,
    *,
    frames: int,
    motion: CameraMotion,
    audio: Path | None,
) -> Path:

    image = tmp_path / "image.png"
    create_image(image)

    original_image = file_hash(image)

    original_audio = file_hash(audio) if audio else None

    output = tmp_path / "complete.mkv"

    shot = make_shot(frames, motion, audio)

    result = components["renderer"].render(
        shot,
        image,
        audio,
        output,
        profile=PROFILE,
    )

    assert result == output
    assert output.is_file()

    metadata = components["probe"].inspect(
        output,
        count_frames=True,
    )

    assert "matroska" in metadata.format_names
    assert metadata.stream_count == 2

    video = metadata.video_streams[0]
    sound = metadata.audio_streams[0]

    assert video.codec_name == "h264"
    assert video.width == 1920
    assert video.height == 1080
    assert video.pixel_format == "yuv420p"
    assert video.average_frame_rate == Fraction(24)
    assert video.counted_frame_count == frames

    assert sound.codec_name == "pcm_s16le"
    assert sound.sample_rate == 48000
    assert sound.channels == 2

    assert file_hash(image) == original_image

    if audio:
        assert file_hash(audio) == original_audio

    assert_clean(tmp_path)

    return output


@pytest.mark.parametrize("motion", MOTIONS)
@pytest.mark.parametrize(
    "mode",
    ["silence", "short-mono", "exact-stereo"],
)
def test_real_complete_shot(components, tmp_path, motion, mode):

    frames = 24
    expected_samples = frames * 2000

    audio = None
    original_pcm = None

    if mode == "short-mono":
        audio = tmp_path / "source.wav"

        create_audio(
            audio,
            samples=12000,
            rate=24000,
            channels=1,
        )

    elif mode == "exact-stereo":
        audio = tmp_path / "source.wav"

        original_pcm = create_audio(
            audio,
            samples=expected_samples,
        )

    output = render_and_verify(
        components,
        tmp_path,
        frames=frames,
        motion=motion,
        audio=audio,
    )

    data = extract_pcm(
        components,
        output,
        tmp_path / "extracted.wav",
        expected_samples,
    )

    if mode == "silence":
        assert not any(data)

    elif mode == "short-mono":
        assert any(data[: 24000 * 4])
        assert not any(data[24000 * 4 :])

    else:
        assert data == original_pcm


@pytest.mark.parametrize("motion", MOTIONS)
def test_real_single_frame(components, tmp_path, motion):

    output = render_and_verify(
        components,
        tmp_path,
        frames=1,
        motion=motion,
        audio=None,
    )

    data = extract_pcm(
        components,
        output,
        tmp_path / "extracted.wav",
        2000,
    )

    assert not any(data)


@pytest.mark.parametrize("frames", [2, 7, 13, 25])
def test_real_fractional_duration(components, tmp_path, frames):

    audio = tmp_path / "source.wav"

    original_pcm = create_audio(
        audio,
        samples=frames * 2000,
    )

    output = render_and_verify(
        components,
        tmp_path,
        frames=frames,
        motion=CameraMotion.STATIC,
        audio=audio,
    )

    data = extract_pcm(
        components,
        output,
        tmp_path / "extracted.wav",
        frames * 2000,
    )

    assert data == original_pcm


@pytest.mark.parametrize("rate", [24000, 192000])
def test_real_very_short_source_audio(components, tmp_path, rate):

    audio = tmp_path / "source.wav"

    create_audio(
        audio,
        samples=1,
        rate=rate,
        channels=1,
    )

    output = render_and_verify(
        components,
        tmp_path,
        frames=1,
        motion=CameraMotion.STATIC,
        audio=audio,
    )

    data = extract_pcm(
        components,
        output,
        tmp_path / "extracted.wav",
        2000,
    )

    boundary = (48000 + rate - 1) // rate

    assert any(data[: boundary * 4])
    assert not any(data[boundary * 4 :])


@pytest.mark.parametrize(
    "kind",
    ["long-audio", "malformed-audio", "missing-image"],
)
def test_real_invalid_assets(components, tmp_path, kind):

    image = tmp_path / "image.png"
    audio = tmp_path / "source.wav"
    output = tmp_path / "complete.mkv"

    if kind != "missing-image":
        create_image(image)

    if kind == "long-audio":
        create_audio(
            audio,
            samples=2001,
        )

    elif kind == "malformed-audio":
        audio.write_bytes(b"invalid WAV")

    else:
        audio = None

    shot = make_shot(1, CameraMotion.STATIC, audio)

    with pytest.raises((AssetValidationError, RenderError)):
        components["renderer"].render(
            shot,
            image,
            audio,
            output,
            profile=PROFILE,
        )

    assert not output.exists()
    assert_clean(tmp_path)


def test_real_existing_output(components, tmp_path):

    image = tmp_path / "image.png"
    create_image(image)

    output = tmp_path / "complete.mkv"
    output.write_bytes(b"existing-output")

    shot = make_shot(1, CameraMotion.STATIC, None)

    with pytest.raises(OutputExistsError):
        components["renderer"].render(
            shot,
            image,
            None,
            output,
            profile=PROFILE,
        )

    assert output.read_bytes() == b"existing-output"
    assert_clean(tmp_path)


def test_real_pre_cancelled(components, tmp_path):

    image = tmp_path / "image.png"
    create_image(image)

    output = tmp_path / "complete.mkv"

    shot = make_shot(1, CameraMotion.STATIC, None)

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        components["renderer"].render(
            shot,
            image,
            None,
            output,
            profile=PROFILE,
            cancel_event=event,
        )

    assert not output.exists()
    assert_clean(tmp_path)


def test_real_pcm_content_mismatch(components, tmp_path):

    image = tmp_path / "image.png"
    create_image(image)

    source = tmp_path / "source.wav"
    reference = tmp_path / "reference.wav"
    video = tmp_path / "video.mkv"
    complete = tmp_path / "complete.mkv"

    create_audio(source, samples=2000, value=4000)
    create_audio(reference, samples=2000, value=8000)

    shot = make_shot(1, CameraMotion.STATIC, source)

    components["video"].render(
        shot,
        image,
        video,
        profile=PROFILE,
    )

    components["renderer"].render(
        shot,
        image,
        source,
        complete,
        profile=PROFILE,
    )

    with pytest.raises(
        MediaValidationError,
        match="Decoded PCM content differs",
    ):
        components["verifier"].verify(
            video,
            reference,
            complete,
            shot=shot,
            profile=PROFILE,
        )

    assert_clean(tmp_path)


def test_real_video_content_mismatch(components, tmp_path):

    image = tmp_path / "image.png"
    alternate = tmp_path / "alternate.png"

    create_image(image)
    create_image(alternate, variant=True)

    reference_video = tmp_path / "reference.mkv"
    reference_audio = tmp_path / "reference.wav"
    complete = tmp_path / "complete.mkv"

    shot = make_shot(1, CameraMotion.STATIC, None)

    components["video"].render(
        shot,
        alternate,
        reference_video,
        profile=PROFILE,
    )

    create_audio(
        reference_audio,
        samples=2000,
        value=0,
    )

    components["renderer"].render(
        shot,
        image,
        None,
        complete,
        profile=PROFILE,
    )

    with pytest.raises(
        MediaValidationError,
        match="Video packet SHA-256 mismatch",
    ):
        components["verifier"].verify(
            reference_video,
            reference_audio,
            complete,
            shot=shot,
            profile=PROFILE,
        )

    assert_clean(tmp_path)
