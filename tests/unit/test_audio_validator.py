"""Unit tests for local PCM WAV audio validation."""

import wave
from pathlib import Path

import pytest

from ai_film_studio.application.ports import AudioValidator
from ai_film_studio.domain.errors import AssetValidationError
from ai_film_studio.infrastructure import audio_validator
from ai_film_studio.infrastructure.audio_validator import (
    WaveAudioValidator,
)


@pytest.fixture
def validator() -> WaveAudioValidator:
    return WaveAudioValidator()


def _write_wav(
    path: Path,
    *,
    channels: int = 1,
    sample_width: int = 2,
    sample_rate: int = 24_000,
    audio_frames: int = 2400,
) -> None:
    """Create a deterministic local PCM WAV fixture."""
    sample = b"\x80" if sample_width == 1 else bytes(sample_width)

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(sample_width)
        audio.setframerate(sample_rate)
        audio.writeframes(sample * channels * audio_frames)


@pytest.mark.parametrize("channels", [1, 2])
@pytest.mark.parametrize("sample_width", [1, 2, 3, 4])
def test_supported_pcm_formats(
    tmp_path: Path,
    validator: WaveAudioValidator,
    channels: int,
    sample_width: int,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(
        path,
        channels=channels,
        sample_width=sample_width,
    )

    validator.validate(path, duration_frames=24)


@pytest.mark.parametrize(
    "sample_rate",
    [
        8_000,
        16_000,
        22_050,
        24_000,
        44_100,
        48_000,
        96_000,
        192_000,
    ],
)
def test_supported_sample_rates(
    tmp_path: Path,
    validator: WaveAudioValidator,
    sample_rate: int,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(
        path,
        sample_rate=sample_rate,
        audio_frames=sample_rate,
    )

    validator.validate(path, duration_frames=24)


@pytest.mark.parametrize(
    "filename",
    ["audio.WAV", "My Audio.wav", "çekim.wav"],
)
def test_valid_audio_filenames(
    tmp_path: Path,
    validator: WaveAudioValidator,
    filename: str,
) -> None:
    path = tmp_path / filename
    _write_wav(path)

    validator.validate(path, duration_frames=24)


def test_audio_validator_protocol(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"
    _write_wav(path)

    provider: AudioValidator = validator

    provider.validate(path, duration_frames=24)


def test_short_audio_accepted(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(path, audio_frames=12_000)

    validator.validate(path, duration_frames=24)


def test_exact_duration_accepted(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(path, audio_frames=24_000)

    validator.validate(path, duration_frames=24)


def test_one_extra_audio_frame_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(path, audio_frames=24_001)

    with pytest.raises(
        AssetValidationError,
        match="duration exceeds",
    ):
        validator.validate(path, duration_frames=24)


def test_fractional_video_frame_boundary(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(
        path,
        sample_rate=44_100,
        audio_frames=1837,
    )

    validator.validate(path, duration_frames=1)


def test_fractional_frame_duration_exceeded(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(
        path,
        sample_rate=44_100,
        audio_frames=1838,
    )

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=1)


@pytest.mark.parametrize("duration_frames", [0, -1, -240])
def test_invalid_shot_duration(
    tmp_path: Path,
    validator: WaveAudioValidator,
    duration_frames: int,
) -> None:
    path = tmp_path / "audio.wav"
    _write_wav(path)

    with pytest.raises(AssetValidationError):
        validator.validate(
            path,
            duration_frames=duration_frames,
        )


@pytest.mark.parametrize("channels", [3, 4, 6])
def test_unsupported_channel_count(
    tmp_path: Path,
    validator: WaveAudioValidator,
    channels: int,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(path, channels=channels)

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


@pytest.mark.parametrize(
    "sample_rate",
    [7999, 192001],
)
def test_unsupported_sample_rate(
    tmp_path: Path,
    validator: WaveAudioValidator,
    sample_rate: int,
) -> None:
    path = tmp_path / "audio.wav"

    _write_wav(path, sample_rate=sample_rate)

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_zero_audio_frames_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "empty.wav"

    _write_wav(path, audio_frames=0)

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_empty_file_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "empty.wav"
    path.write_bytes(b"")

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_invalid_wav_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"Not a WAV file.")

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_truncated_pcm_payload_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "truncated.wav"

    _write_wav(path, audio_frames=2400)

    data = path.read_bytes()
    path.write_bytes(data[:-20])

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_incomplete_sample_frame_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "truncated.wav"

    _write_wav(
        path,
        channels=2,
        sample_width=2,
    )

    data = path.read_bytes()
    path.write_bytes(data[:-1])

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


@pytest.mark.parametrize(
    "format_code",
    [3, 6, 65534],
)
def test_unsupported_wav_encoding(
    tmp_path: Path,
    validator: WaveAudioValidator,
    format_code: int,
) -> None:
    path = tmp_path / "unsupported.wav"
    _write_wav(path)

    data = bytearray(path.read_bytes())

    # Modify the format code in the generated WAV fixture.
    data[20:22] = format_code.to_bytes(2, "little")

    path.write_bytes(data)

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


@pytest.mark.parametrize(
    "filename",
    ["audio.mp3", "audio.flac", "audio"],
)
def test_unsupported_audio_extension(
    tmp_path: Path,
    validator: WaveAudioValidator,
    filename: str,
) -> None:
    path = tmp_path / filename
    _write_wav(path)

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_missing_audio_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    with pytest.raises(AssetValidationError):
        validator.validate(
            tmp_path / "missing.wav",
            duration_frames=24,
        )


def test_directory_as_audio_rejected(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "directory.wav"
    path.mkdir()

    with pytest.raises(AssetValidationError):
        validator.validate(path, duration_frames=24)


def test_chunked_pcm_reading(
    tmp_path: Path,
    validator: WaveAudioValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "audio.wav"
    _write_wav(path, audio_frames=25)

    monkeypatch.setattr(
        audio_validator,
        "READ_CHUNK_FRAMES",
        8,
    )

    validator.validate(path, duration_frames=24)


def test_audio_source_is_not_modified(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"
    _write_wav(path)

    original = path.read_bytes()

    validator.validate(path, duration_frames=24)

    assert path.read_bytes() == original


def test_audio_resources_are_closed(
    tmp_path: Path,
    validator: WaveAudioValidator,
) -> None:
    path = tmp_path / "audio.wav"
    _write_wav(path)

    validator.validate(path, duration_frames=24)

    path.unlink()

    assert not path.exists()
