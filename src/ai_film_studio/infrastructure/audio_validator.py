"""Local PCM WAV audio validation."""

import wave
from pathlib import Path
from struct import error as StructError

from ai_film_studio.domain.errors import AssetValidationError

VIDEO_FPS = 24
MIN_SAMPLE_RATE = 8_000
MAX_SAMPLE_RATE = 192_000
READ_CHUNK_FRAMES = 65_536

_SUPPORTED_CHANNELS = frozenset({1, 2})
_SUPPORTED_SAMPLE_WIDTHS = frozenset({1, 2, 3, 4})


class WaveAudioValidator:
    """Validate local PCM WAV audio and shot duration."""

    def validate(
        self,
        path: Path,
        *,
        duration_frames: int,
    ) -> None:
        """Validate WAV metadata, PCM data and duration.

        Raises:
            AssetValidationError: If audio validation fails.
        """
        if type(duration_frames) is not int or duration_frames <= 0:
            raise AssetValidationError("Shot duration must be a positive integer frame count.")

        if path.suffix.lower() != ".wav":
            raise AssetValidationError(f"Unsupported audio extension: {path}")

        try:
            with wave.open(str(path), "rb") as audio:
                self._validate_metadata(
                    audio,
                    duration_frames,
                    path,
                )
                self._validate_audio_data(audio, path)

        except (
            OSError,
            wave.Error,
            EOFError,
            ValueError,
            StructError,
        ) as exc:
            raise AssetValidationError(f"Invalid or unreadable WAV audio: {path}: {exc}") from exc

    def _validate_metadata(
        self,
        audio: wave.Wave_read,
        duration_frames: int,
        path: Path,
    ) -> None:
        """Validate PCM metadata and exact duration."""
        channels = audio.getnchannels()
        sample_width = audio.getsampwidth()
        sample_rate = audio.getframerate()
        audio_frames = audio.getnframes()

        if audio.getcomptype() != "NONE":
            raise AssetValidationError(f"Compressed WAV audio is unsupported: {path}")

        if channels not in _SUPPORTED_CHANNELS:
            raise AssetValidationError(f"Unsupported audio channel count: {channels}")

        if sample_width not in _SUPPORTED_SAMPLE_WIDTHS:
            raise AssetValidationError(f"Unsupported audio sample width: {sample_width}")

        if not MIN_SAMPLE_RATE <= sample_rate <= MAX_SAMPLE_RATE:
            raise AssetValidationError(f"Unsupported audio sample rate: {sample_rate}")

        if audio_frames <= 0:
            raise AssetValidationError(f"WAV audio contains no sample frames: {path}")

        if audio_frames * VIDEO_FPS > duration_frames * sample_rate:
            raise AssetValidationError(f"Audio duration exceeds shot duration: {path}")

    def _validate_audio_data(
        self,
        audio: wave.Wave_read,
        path: Path,
    ) -> None:
        """Read and verify declared PCM data in bounded chunks."""
        frame_size = audio.getnchannels() * audio.getsampwidth()
        remaining_frames = audio.getnframes()

        while remaining_frames > 0:
            requested_frames = min(
                remaining_frames,
                READ_CHUNK_FRAMES,
            )

            data = audio.readframes(requested_frames)
            expected_bytes = requested_frames * frame_size

            if len(data) != expected_bytes:
                raise AssetValidationError(f"Truncated or incomplete WAV audio: {path}")

            remaining_frames -= requested_frames

        if audio.readframes(1):
            raise AssetValidationError(f"Unexpected trailing PCM data: {path}")
