"""Integration tests for full local media decoding."""

import hashlib
import json
import wave
from pathlib import Path
from threading import Event

import pytest

from ai_film_studio.domain.errors import (
    DependencyError,
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.infrastructure.decode_validator import (
    FFmpegDecodeValidator,
)
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
    FFmpegExecutables,
)
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.process_runner import (
    ProcessRunner,
)


@pytest.fixture
def executables() -> FFmpegExecutables:
    try:
        return FFmpegDiscovery().discover()
    except DependencyError as exc:
        pytest.skip(f"Local FFmpeg unavailable: {exc}")


@pytest.fixture
def validator(
    executables: FFmpegExecutables,
) -> FFmpegDecodeValidator:
    return FFmpegDecodeValidator(
        executables.ffmpeg,
        ProcessRunner(),
        timeout=30,
    )


def _create_video(
    executables: FFmpegExecutables,
    path: Path,
    audio_codec: str,
) -> None:
    ProcessRunner().run(
        executables.ffmpeg,
        [
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            audio_codec,
            str(path),
        ],
        timeout=30,
    )


def _create_wav(path: Path) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(2)
        audio.setsampwidth(2)
        audio.setframerate(48000)
        audio.writeframes(bytes(192000))


@pytest.mark.parametrize(
    ("extension", "audio_codec"),
    [
        (".mp4", "aac"),
        (".mkv", "pcm_s16le"),
    ],
)
def test_real_video_decode(
    executables: FFmpegExecutables,
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
    extension: str,
    audio_codec: str,
) -> None:
    path = tmp_path / f"Film çekimi{extension}"

    _create_video(
        executables,
        path,
        audio_codec,
    )

    before_hash = hashlib.sha256(path.read_bytes()).hexdigest()

    before_files = set(tmp_path.iterdir())

    validator.validate(path)

    after_hash = hashlib.sha256(path.read_bytes()).hexdigest()

    assert after_hash == before_hash
    assert set(tmp_path.iterdir()) == before_files


def test_real_wav_decode(
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
) -> None:
    path = tmp_path / "audio.wav"
    _create_wav(path)

    original = path.read_bytes()

    validator.validate(path)

    assert path.read_bytes() == original
    assert set(tmp_path.iterdir()) == {path}


@pytest.mark.parametrize(
    "extension",
    [".mp4", ".mkv", ".wav"],
)
def test_malformed_media_rejected(
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
    extension: str,
) -> None:
    path = tmp_path / f"invalid{extension}"
    path.write_bytes(b"Invalid media content")

    with pytest.raises(MediaValidationError):
        validator.validate(path)


def test_truncated_wav_payload_rejected(
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
) -> None:
    path = tmp_path / "truncated.wav"

    _create_wav(path)

    content = path.read_bytes()

    # Preserve the WAV header but truncate its audio payload.
    path.write_bytes(content[:-10001])

    with pytest.raises(MediaValidationError):
        validator.validate(path)


def test_empty_wav_rejected(
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
) -> None:
    path = tmp_path / "empty.wav"

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(2)
        audio.setsampwidth(2)
        audio.setframerate(48000)
        audio.writeframes(b"")

    with pytest.raises(MediaValidationError):
        validator.validate(path)


def test_real_decode_cancellation(
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
) -> None:
    path = tmp_path / "audio.wav"
    _create_wav(path)

    event = Event()
    event.set()

    original = path.read_bytes()

    with pytest.raises(ProcessCancelledError):
        validator.validate(
            path,
            cancel_event=event,
        )

    assert path.read_bytes() == original


def _damage_last_video_packet(
    executables: FFmpegExecutables,
    path: Path,
) -> None:
    """Damage the last video packet without changing container size."""
    result = ProcessRunner().run(
        executables.ffprobe,
        [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-select_streams",
            "v:0",
            "-show_packets",
            "-show_entries",
            "packet=pos,size",
            "-of",
            "json",
            "-i",
            str(path),
        ],
        timeout=30,
    )

    payload = json.loads(result.stdout)
    packets = payload["packets"]

    assert len(packets) > 100

    packet = packets[-1]

    position = int(packet["pos"])
    size = int(packet["size"])

    data = bytearray(path.read_bytes())

    assert position >= 0
    assert size > 4
    assert position + size <= len(data)

    # Damage only the final video packet.
    data[position : position + size] = bytes(size)

    path.write_bytes(data)


def test_metadata_passes_but_decode_fails(
    executables: FFmpegExecutables,
    validator: FFmpegDecodeValidator,
    tmp_path: Path,
) -> None:
    path = tmp_path / "damaged-payload.mp4"

    ProcessRunner().run(
        executables.ffmpeg,
        [
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-n",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24",
            "-t",
            "12",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "24",
            "-bf",
            "0",
            "-an",
            str(path),
        ],
        timeout=30,
    )

    probe = FFprobeAdapter(
        executables.ffprobe,
        ProcessRunner(),
        timeout=30,
    )

    # Verify the original fixture.
    validator.validate(path)

    before = probe.inspect(path)
    original_size = path.stat().st_size
    original_content = path.read_bytes()

    assert before.video_streams[0].reported_frame_count == 288

    # Damage only the final video packet.
    _damage_last_video_packet(executables, path)

    assert path.stat().st_size == original_size
    assert path.read_bytes() != original_content

    # Basic metadata inspection should still succeed.
    after = probe.inspect(
        path,
        count_frames=False,
    )

    assert after.video_streams[0].codec_name == "h264"
    assert after.video_streams[0].width == 320
    assert after.video_streams[0].height == 180
    assert after.video_streams[0].reported_frame_count == 288

    damaged_content = path.read_bytes()

    # Full decoding must detect the damaged packet.
    with pytest.raises(MediaValidationError):
        validator.validate(path)

    assert path.read_bytes() == damaged_content
