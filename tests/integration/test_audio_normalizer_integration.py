"""Real FFmpeg audio normalization integration tests."""

import wave
from pathlib import Path
from struct import pack, unpack

import pytest

from ai_film_studio.domain.errors import (
    AssetValidationError,
    OutputExistsError,
)
from ai_film_studio.infrastructure.audio_normalizer import (
    FFmpegAudioNormalizer,
)
from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
from ai_film_studio.infrastructure.decode_validator import FFmpegDecodeValidator
from ai_film_studio.infrastructure.ffmpeg import FFmpegDiscovery
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.process_runner import ProcessRunner


@pytest.fixture
def normalizer() -> FFmpegAudioNormalizer:
    tools = FFmpegDiscovery().discover()
    runner = ProcessRunner()

    return FFmpegAudioNormalizer(
        tools.ffmpeg,
        runner,
        FFprobeAdapter(tools.ffprobe, runner),
        FFmpegDecodeValidator(tools.ffmpeg, runner),
        WaveAudioValidator(),
    )


def create_audio(
    path: Path,
    rate: int,
    channels: int,
    samples: int,
) -> bytes:
    frame = pack("<h", 4000) if channels == 1 else pack("<hh", 4000, -3000)

    data = frame * samples

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(data)

    return data


def read_normalized(
    path: Path,
    expected_samples: int,
) -> bytes:
    with wave.open(str(path), "rb") as audio:
        assert audio.getnchannels() == 2
        assert audio.getframerate() == 48000
        assert audio.getsampwidth() == 2
        assert audio.getcomptype() == "NONE"
        assert audio.getnframes() == expected_samples

        data = audio.readframes(expected_samples)

    assert len(data) == expected_samples * 4
    return data


@pytest.mark.parametrize("frames", [1, 13, 24, 120])
def test_real_silence(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
    frames: int,
) -> None:
    target = tmp_path / "silence.wav"

    result = normalizer.normalize(
        None,
        target,
        duration_frames=frames,
    )

    data = read_normalized(result, frames * 2000)

    assert not any(data)
    assert not list(tmp_path.glob(".audio-normalize-*"))


@pytest.mark.parametrize("rate", [8000, 24000, 44100, 48000, 96000])
def test_real_resampling_and_padding(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
    rate: int,
) -> None:
    source = tmp_path / "input.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, rate, 1, rate)

    original = source.read_bytes()

    normalizer.normalize(
        source,
        target,
        duration_frames=48,
    )

    data = read_normalized(target, 96000)

    active = data[: 48000 * 4]
    silence = data[48000 * 4 :]

    assert any(active)
    assert not any(silence)

    left, right = unpack("<hh", active[4800 * 4 : 4801 * 4])

    assert left == right
    assert left != 0

    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".audio-normalize-*"))


@pytest.mark.parametrize("frames", [1, 13, 120])
def test_real_stereo_pcm_preservation(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
    frames: int,
) -> None:
    source = tmp_path / "stereo.wav"
    target = tmp_path / "normalized.wav"

    original_pcm = create_audio(
        source,
        48000,
        2,
        frames * 2000,
    )

    original_file = source.read_bytes()

    normalizer.normalize(
        source,
        target,
        duration_frames=frames,
    )

    assert (
        read_normalized(
            target,
            frames * 2000,
        )
        == original_pcm
    )

    assert source.read_bytes() == original_file


def test_real_fractional_audio_duration(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
) -> None:
    source = tmp_path / "fractional.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, 44100, 1, 12345)

    normalizer.normalize(
        source,
        target,
        duration_frames=13,
    )

    data = read_normalized(target, 26000)

    assert any(data[: 12000 * 4])
    assert not any(data[14000 * 4 :])


def test_real_one_frame_audio(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
) -> None:
    source = tmp_path / "one-frame.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, 24000, 1, 1000)

    normalizer.normalize(
        source,
        target,
        duration_frames=1,
    )

    assert any(read_normalized(target, 2000))


def test_real_long_audio_rejected(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
) -> None:
    source = tmp_path / "long.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, 48000, 1, 2001)

    original = source.read_bytes()

    with pytest.raises(AssetValidationError):
        normalizer.normalize(
            source,
            target,
            duration_frames=1,
        )

    assert not target.exists()
    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".audio-normalize-*"))


def test_real_malformed_audio_rejected(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
) -> None:
    source = tmp_path / "malformed.wav"
    target = tmp_path / "normalized.wav"

    source.write_bytes(b"invalid-wav")

    with pytest.raises(AssetValidationError):
        normalizer.normalize(
            source,
            target,
            duration_frames=1,
        )

    assert not target.exists()
    assert not list(tmp_path.glob(".audio-normalize-*"))


def test_real_existing_output_preserved(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
) -> None:
    target = tmp_path / "existing.wav"
    target.write_bytes(b"existing-output")

    with pytest.raises(OutputExistsError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    assert target.read_bytes() == b"existing-output"


@pytest.mark.parametrize("width", [1, 2, 3, 4])
@pytest.mark.parametrize("channels", [1, 2])
def test_real_pcm_bit_depth_conversion(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
    width: int,
    channels: int,
) -> None:
    source = tmp_path / "bit-depth.wav"
    target = tmp_path / "normalized.wav"

    values = {
        1: bytes([160]),
        2: pack("<h", 8192),
        3: (2097152).to_bytes(3, "little", signed=True),
        4: pack("<i", 536870912),
    }

    sample = values[width]
    frames = 24000

    with wave.open(str(source), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(24000)
        audio.writeframes(sample * channels * frames)

    original = source.read_bytes()

    normalizer.normalize(
        source,
        target,
        duration_frames=48,
    )

    data = read_normalized(target, 96000)

    active = data[: 48000 * 4]
    silence = data[48000 * 4 :]

    assert any(active)
    assert not any(silence)

    left, right = unpack(
        "<hh",
        active[1000 * 4 : 1001 * 4],
    )

    assert left == right

    expected = 8192 if channels == 2 else 5793

    assert abs(left - expected) <= 64

    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".audio-normalize-*"))


@pytest.mark.parametrize("rate", [8000, 24000, 44100, 96000, 192000])
@pytest.mark.parametrize("samples", [1, 8, 16, 32, 64])
def test_real_very_short_audio_preservation(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
    rate: int,
    samples: int,
) -> None:
    source = tmp_path / "very-short.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, rate, 1, samples)

    original = source.read_bytes()

    normalizer.normalize(
        source,
        target,
        duration_frames=1,
    )

    data = read_normalized(target, 2000)

    assert any(data), f"Nonzero source became silence: rate={rate}, samples={samples}"

    converted_samples = (samples * 48000 + rate - 1) // rate

    active = data[: converted_samples * 4]
    silence = data[converted_samples * 4 :]

    assert any(active)
    assert not any(silence)
    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".audio-normalize-*"))


def test_real_truncated_wave_rejected(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
) -> None:
    source = tmp_path / "truncated.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, 48000, 2, 2000)

    original = source.read_bytes()

    source.write_bytes(original[:-100])

    damaged = source.read_bytes()

    with pytest.raises(AssetValidationError):
        normalizer.normalize(
            source,
            target,
            duration_frames=1,
        )

    assert not target.exists()
    assert source.read_bytes() == damaged
    assert not list(tmp_path.glob(".audio-normalize-*"))


@pytest.mark.parametrize("rate", [24000, 44100, 96000, 192000])
@pytest.mark.parametrize("samples", [1023, 1024, 1025])
def test_real_resampling_threshold(
    normalizer: FFmpegAudioNormalizer,
    tmp_path: Path,
    rate: int,
    samples: int,
) -> None:
    source = tmp_path / "threshold.wav"
    target = tmp_path / "normalized.wav"

    create_audio(source, rate, 1, samples)

    original = source.read_bytes()

    normalizer.normalize(
        source,
        target,
        duration_frames=4,
    )

    data = read_normalized(target, 8000)

    converted_samples = (samples * 48000 + rate - 1) // rate

    active = data[: converted_samples * 4]
    silence = data[converted_samples * 4 :]

    assert any(active)
    assert not any(silence)

    assert source.read_bytes() == original
    assert not list(tmp_path.glob(".audio-normalize-*"))
