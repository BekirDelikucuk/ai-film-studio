"""Unit tests for local audio normalization."""

import wave
from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Any
from unittest.mock import Mock

import pytest

from ai_film_studio.application.ports import AudioNormalizer
from ai_film_studio.domain.errors import (
    AssetValidationError,
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.media import MediaMetadata, StreamMetadata
from ai_film_studio.infrastructure.audio_normalizer import (
    MAX_PCM_BYTES,
    FFmpegAudioNormalizer,
)
from ai_film_studio.infrastructure.process_runner import ProcessResult


def write_pcm(
    path: Path,
    *,
    samples: int = 2000,
    rate: int = 48000,
    channels: int = 2,
    width: int = 2,
    value: int = 0,
) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(width)
        audio.setframerate(rate)
        audio.writeframes(bytes([value]) * samples * channels * width)


@pytest.fixture
def runner() -> Mock:
    mock = Mock()

    def run(
        executable: Path,
        arguments: list[str],
        **kwargs: Any,
    ) -> ProcessResult:
        write_pcm(Path(arguments[-1]))

        return ProcessResult(
            command=(str(executable), *arguments),
            returncode=0,
            stdout="",
            stderr="",
            elapsed_seconds=0.01,
        )

    mock.run.side_effect = run
    return mock


@pytest.fixture
def probe(tmp_path: Path) -> Mock:
    mock = Mock()

    mock.inspect.return_value = MediaMetadata(
        path=tmp_path / "normalized.wav",
        format_names=("wav",),
        streams=(
            StreamMetadata(
                index=0,
                codec_type="audio",
                codec_name="pcm_s16le",
                sample_rate=48000,
                channels=2,
                channel_layout="stereo",
            ),
        ),
    )

    return mock


@pytest.fixture
def decoder() -> Mock:
    return Mock()


@pytest.fixture
def validator() -> Mock:
    return Mock()


@pytest.fixture
def normalizer(
    runner: Mock,
    probe: Mock,
    decoder: Mock,
    validator: Mock,
    tmp_path: Path,
) -> AudioNormalizer:
    return FFmpegAudioNormalizer(
        tmp_path / "ffmpeg.exe",
        runner,
        probe,
        decoder,
        validator,
        timeout=45.0,
    )


@pytest.fixture
def source_path(tmp_path: Path) -> Path:
    source = tmp_path / "input.wav"
    write_pcm(source, samples=500, rate=24000, channels=1)
    return source


def assert_clean(tmp_path: Path) -> None:
    assert not list(tmp_path.glob(".audio-normalize-*"))


def test_generate_silence(
    normalizer: AudioNormalizer,
    runner: Mock,
    validator: Mock,
    tmp_path: Path,
) -> None:
    target = tmp_path / "silence.wav"

    result = normalizer.normalize(
        None,
        target,
        duration_frames=1,
    )

    assert result == target

    with wave.open(str(target), "rb") as audio:
        assert audio.getnframes() == 2000
        assert not any(audio.readframes(2000))

    arguments = runner.run.call_args.args[1]

    assert "anullsrc=r=48000:cl=stereo" in arguments
    assert "-n" in arguments
    assert runner.run.call_args.kwargs["timeout"] == 45.0

    validator.validate.assert_not_called()
    assert_clean(tmp_path)


def test_normalization_arguments(
    normalizer: AudioNormalizer,
    runner: Mock,
    validator: Mock,
    source_path: Path,
    tmp_path: Path,
) -> None:
    original = source_path.read_bytes()

    normalizer.normalize(
        source_path,
        tmp_path / "normalized.wav",
        duration_frames=1,
    )

    arguments = runner.run.call_args.args[1]
    audio_filter = arguments[arguments.index("-af") + 1]

    assert "aresample=48000" in audio_filter
    assert "sample_fmts=s16" in audio_filter
    assert "channel_layouts=stereo" in audio_filter
    assert "apad=whole_len=2000" in audio_filter
    assert "atrim=end_sample=2000" in audio_filter
    assert "asetpts=N/SR/TB" in audio_filter

    assert arguments[arguments.index("-c:a") + 1] == "pcm_s16le"
    assert arguments[arguments.index("-ar") + 1] == "48000"
    assert arguments[arguments.index("-ac") + 1] == "2"

    staged = Path(arguments[arguments.index("-i") + 1])

    assert staged != source_path
    assert staged.name == "input.wav"

    validator.validate.assert_called_once_with(
        staged,
        duration_frames=1,
    )

    assert source_path.read_bytes() == original
    assert not staged.exists()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, False, 1.0, "24", None],
)
def test_invalid_frame_count(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
    frames: Any,
) -> None:
    target = tmp_path / "invalid.wav"

    with pytest.raises(RenderError):
        normalizer.normalize(
            None,
            target,
            duration_frames=frames,
        )

    runner.run.assert_not_called()
    assert not target.exists()


def test_wav_size_limit(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
) -> None:
    frames = MAX_PCM_BYTES // 8000 + 1

    with pytest.raises(RenderError, match="WAV size"):
        normalizer.normalize(
            None,
            tmp_path / "oversize.wav",
            duration_frames=frames,
        )

    runner.run.assert_not_called()


def test_existing_output_preserved(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
) -> None:
    target = tmp_path / "existing.wav"
    target.write_bytes(b"existing-content")

    with pytest.raises(OutputExistsError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    assert target.read_bytes() == b"existing-content"
    runner.run.assert_not_called()


@pytest.mark.parametrize(
    "kind",
    ["relative", "missing", "directory", "wrong-extension"],
)
def test_invalid_source(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
    kind: str,
) -> None:
    if kind == "relative":
        source = Path("relative.wav")
    elif kind == "missing":
        source = tmp_path / "missing.wav"
    elif kind == "directory":
        source = tmp_path / "directory.wav"
        source.mkdir()
    else:
        source = tmp_path / "audio.mp3"
        source.write_bytes(b"invalid")

    with pytest.raises(AssetValidationError):
        normalizer.normalize(
            source,
            tmp_path / "output.wav",
            duration_frames=1,
        )

    runner.run.assert_not_called()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    "kind",
    ["relative", "wrong-extension", "missing-parent"],
)
def test_invalid_output(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
    kind: str,
) -> None:
    if kind == "relative":
        target = Path("relative.wav")
    elif kind == "wrong-extension":
        target = tmp_path / "output.mp3"
    else:
        target = tmp_path / "missing" / "output.wav"

    with pytest.raises(RenderError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    runner.run.assert_not_called()
    assert_clean(tmp_path)


def test_rejected_input_cleans_workspace(
    normalizer: AudioNormalizer,
    runner: Mock,
    validator: Mock,
    source_path: Path,
    tmp_path: Path,
) -> None:
    validator.validate.side_effect = AssetValidationError("Invalid input.")

    target = tmp_path / "output.wav"

    with pytest.raises(AssetValidationError):
        normalizer.normalize(
            source_path,
            target,
            duration_frames=1,
        )

    runner.run.assert_not_called()
    assert not target.exists()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ProcessExecutionError, RenderError),
        (ProcessTimeoutError, ProcessTimeoutError),
        (ProcessCancelledError, ProcessCancelledError),
    ],
)
def test_process_failure(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
    error: type[Exception],
    expected: type[Exception],
) -> None:
    runner.run.side_effect = error("Process failure.")

    target = tmp_path / "output.wav"

    with pytest.raises(expected):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    assert not target.exists()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("codec_name", "pcm_s24le"),
        ("sample_rate", 44100),
        ("channels", 1),
        ("channel_layout", "mono"),
    ],
)
def test_invalid_metadata_rejected(
    normalizer: AudioNormalizer,
    probe: Mock,
    decoder: Mock,
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    metadata = probe.inspect.return_value

    probe.inspect.return_value = replace(
        metadata,
        streams=(
            replace(
                metadata.audio_streams[0],
                **{field: value},
            ),
        ),
    )

    target = tmp_path / "output.wav"

    with pytest.raises(MediaValidationError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    decoder.validate.assert_not_called()
    assert not target.exists()
    assert_clean(tmp_path)


@pytest.mark.parametrize(
    ("samples", "rate", "channels", "width", "value"),
    [
        (1999, 48000, 2, 2, 0),
        (2001, 48000, 2, 2, 0),
        (2000, 44100, 2, 2, 0),
        (2000, 48000, 1, 2, 0),
        (2000, 48000, 2, 1, 0),
        (2000, 48000, 2, 2, 1),
    ],
)
def test_invalid_pcm_rejected(
    normalizer: AudioNormalizer,
    runner: Mock,
    probe: Mock,
    tmp_path: Path,
    samples: int,
    rate: int,
    channels: int,
    width: int,
    value: int,
) -> None:
    def run(
        executable: Path,
        arguments: list[str],
        **kwargs: Any,
    ) -> ProcessResult:
        write_pcm(
            Path(arguments[-1]),
            samples=samples,
            rate=rate,
            channels=channels,
            width=width,
            value=value,
        )

        return ProcessResult(
            command=(str(executable), *arguments),
            returncode=0,
            stdout="",
            stderr="",
            elapsed_seconds=0.01,
        )

    runner.run.side_effect = run

    target = tmp_path / "output.wav"

    with pytest.raises(MediaValidationError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    probe.inspect.assert_not_called()
    assert not target.exists()
    assert_clean(tmp_path)


def test_decode_failure_prevents_publication(
    normalizer: AudioNormalizer,
    decoder: Mock,
    tmp_path: Path,
) -> None:
    decoder.validate.side_effect = MediaValidationError("Decode failed.")

    target = tmp_path / "output.wav"

    with pytest.raises(MediaValidationError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    assert not target.exists()
    assert_clean(tmp_path)


def test_pre_cancelled_normalization(
    normalizer: AudioNormalizer,
    runner: Mock,
    tmp_path: Path,
) -> None:
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        normalizer.normalize(
            None,
            tmp_path / "output.wav",
            duration_frames=1,
            cancel_event=event,
        )

    runner.run.assert_not_called()
    assert_clean(tmp_path)


def test_cancellation_before_publication(
    normalizer: AudioNormalizer,
    decoder: Mock,
    tmp_path: Path,
) -> None:
    event = Event()
    target = tmp_path / "output.wav"

    def cancel(*args: Any, **kwargs: Any) -> None:
        event.set()

    decoder.validate.side_effect = cancel

    with pytest.raises(ProcessCancelledError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
            cancel_event=event,
        )

    assert not target.exists()
    assert_clean(tmp_path)


def test_output_collision_during_normalization(
    normalizer: AudioNormalizer,
    decoder: Mock,
    tmp_path: Path,
) -> None:
    target = tmp_path / "output.wav"

    def create_output(*args: Any, **kwargs: Any) -> None:
        target.write_bytes(b"external-output")

    decoder.validate.side_effect = create_output

    with pytest.raises(OutputExistsError):
        normalizer.normalize(
            None,
            target,
            duration_frames=1,
        )

    assert target.read_bytes() == b"external-output"
    assert_clean(tmp_path)
