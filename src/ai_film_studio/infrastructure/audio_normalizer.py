"""Local FFmpeg audio normalization infrastructure."""

import os
import shutil
import wave
from pathlib import Path
from struct import error as StructError
from tempfile import TemporaryDirectory
from threading import Event

from ai_film_studio.application.ports import (
    AudioValidator,
    MediaDecodeValidator,
    MediaProbe,
)
from ai_film_studio.domain.errors import (
    AssetValidationError,
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.infrastructure.process_runner import ProcessRunner

AUDIO_SAMPLE_RATE = 48000
AUDIO_CHANNELS = 2
AUDIO_SAMPLE_WIDTH = 2
VIDEO_FPS = 24
SAMPLES_PER_FRAME = AUDIO_SAMPLE_RATE // VIDEO_FPS
READ_CHUNK_FRAMES = 65536
MIN_RESAMPLE_INPUT_SAMPLES = 1024

# Conservative classic RIFF/WAV size ceiling.
MAX_PCM_BYTES = (2**32 - 1) - 4096


class FFmpegAudioNormalizer:
    """Normalize local WAV audio or generate exact silence."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        decoder: MediaDecodeValidator,
        validator: AudioValidator,
        *,
        timeout: float = 120.0,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._probe = probe
        self._decoder = decoder
        self._validator = validator
        self._timeout = timeout

    def normalize(
        self,
        audio_path: Path | None,
        output_path: Path,
        *,
        duration_frames: int,
        cancel_event: Event | None = None,
    ) -> Path:
        """Create verified PCM WAV without replacing existing output."""

        target_samples = self._target_samples(duration_frames)

        self._check_cancelled(cancel_event)

        source = self._validate_source(audio_path) if audio_path is not None else None

        target = self._validate_output(output_path)

        try:
            with TemporaryDirectory(
                prefix=".audio-normalize-",
                dir=target.parent,
            ) as directory:
                workspace = Path(directory)
                temporary = workspace / "normalized.wav"
                staged = None
                short_audio_samples: int | None = None

                if source is not None:
                    staged = workspace / "input.wav"

                    shutil.copyfile(source, staged)

                    self._check_cancelled(cancel_event)

                    self._validator.validate(
                        staged,
                        duration_frames=duration_frames,
                    )

                    with wave.open(str(staged), "rb") as audio:
                        source_rate = audio.getframerate()
                        source_samples = audio.getnframes()

                    if (
                        source_rate != AUDIO_SAMPLE_RATE
                        and source_samples < MIN_RESAMPLE_INPUT_SAMPLES
                    ):
                        short_audio_samples = (
                            source_samples * AUDIO_SAMPLE_RATE + source_rate - 1
                        ) // source_rate

                self._check_cancelled(cancel_event)

                arguments = self._build_arguments(
                    staged,
                    temporary,
                    target_samples,
                    short_audio_samples,
                )

                self._execute(arguments, cancel_event)

                self._check_cancelled(cancel_event)

                self._verify_pcm(
                    temporary,
                    target_samples,
                    require_silence=source is None,
                    cancel_event=cancel_event,
                )

                metadata = self._probe.inspect(
                    temporary,
                    cancel_event=cancel_event,
                )

                if (
                    "wav" not in metadata.format_names
                    or metadata.stream_count != 1
                    or len(metadata.audio_streams) != 1
                ):
                    raise MediaValidationError("Expected a single WAV audio stream.")

                stream = metadata.audio_streams[0]

                if (
                    stream.codec_name != "pcm_s16le"
                    or stream.sample_rate != AUDIO_SAMPLE_RATE
                    or stream.channels != AUDIO_CHANNELS
                    or stream.channel_layout not in (None, "stereo")
                ):
                    raise MediaValidationError("Unexpected normalized audio profile.")

                self._decoder.validate(
                    temporary,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._publish(temporary, target)

        except OSError as exc:
            raise RenderError(f"Audio normalization failed: {exc}") from exc

        return target

    @staticmethod
    def _target_samples(duration_frames: int) -> int:
        """Calculate an exact integer sample target."""

        if type(duration_frames) is not int or duration_frames <= 0:
            raise RenderError("Duration frames must be a positive integer.")

        samples = duration_frames * SAMPLES_PER_FRAME

        if samples * AUDIO_CHANNELS * AUDIO_SAMPLE_WIDTH > MAX_PCM_BYTES:
            raise RenderError("Requested audio exceeds the supported WAV size.")

        return samples

    @staticmethod
    def _validate_source(path: Path) -> Path:
        """Validate the local WAV source path."""

        if not path.is_absolute() or path.drive.startswith("\\\\"):
            raise AssetValidationError("Audio source must be an absolute local path.")

        try:
            resolved = path.resolve(strict=True)

            if (
                resolved.drive.startswith("\\\\")
                or not resolved.is_file()
                or resolved.suffix.lower() != ".wav"
            ):
                raise AssetValidationError(f"Invalid WAV source: {path}")

        except (OSError, RuntimeError, ValueError) as exc:
            raise AssetValidationError(f"Unable to resolve WAV source: {path}") from exc

        return resolved

    @staticmethod
    def _validate_output(path: Path) -> Path:
        """Validate the output without creating or replacing it."""

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".wav":
            raise RenderError("Output must be an absolute local WAV path.")

        if os.path.lexists(path):
            raise OutputExistsError(f"Audio output already exists: {path}")

        try:
            parent = path.parent.resolve(strict=True)

            if parent.drive.startswith("\\\\") or not parent.is_dir():
                raise RenderError(f"Invalid audio output directory: {parent}")

            target = parent / path.name

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Unable to resolve audio output: {path}") from exc

        if os.path.lexists(target):
            raise OutputExistsError(f"Audio output already exists: {target}")

        return target

    @staticmethod
    def _build_arguments(
        source: Path | None,
        output: Path,
        target_samples: int,
        short_audio_samples: int | None = None,
    ) -> list[str]:
        """Build the verified FFmpeg normalization pipeline."""

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
        ]

        if source is None:
            arguments += [
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
            ]
        else:
            arguments += [
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "wav",
                "-f",
                "wav",
                "-i",
                str(source),
            ]

        filters: list[str] = []

        if short_audio_samples is not None:
            filters.append(f"apad=whole_len={MIN_RESAMPLE_INPUT_SAMPLES}")

        filters.extend(
            [
                "aresample=48000",
                "aformat=sample_fmts=s16:channel_layouts=stereo",
            ]
        )

        if short_audio_samples is not None:
            filters.append(f"atrim=end_sample={short_audio_samples}")

        filters.extend(
            [
                f"apad=whole_len={target_samples}",
                f"atrim=end_sample={target_samples}",
                "asetpts=N/SR/TB",
            ]
        )

        audio_filter = ",".join(filters)

        return arguments + [
            "-map",
            "0:a:0",
            "-af",
            audio_filter,
            "-c:a",
            "pcm_s16le",
            "-ar",
            str(AUDIO_SAMPLE_RATE),
            "-ac",
            str(AUDIO_CHANNELS),
            "-vn",
            "-sn",
            "-dn",
            "-f",
            "wav",
            str(output),
        ]

    def _execute(
        self,
        arguments: list[str],
        cancel_event: Event | None,
    ) -> None:
        """Execute FFmpeg with strict error handling."""

        try:
            result = self._runner.run(
                self._executable,
                arguments,
                timeout=self._timeout,
                cancel_event=cancel_event,
            )

        except (ProcessTimeoutError, ProcessCancelledError):
            raise

        except ProcessExecutionError as exc:
            raise RenderError(f"FFmpeg audio normalization failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise RenderError("FFmpeg reported an audio normalization error.")

    def _verify_pcm(
        self,
        path: Path,
        target_samples: int,
        *,
        require_silence: bool,
        cancel_event: Event | None,
    ) -> None:
        """Verify exact PCM dimensions and readable sample data."""

        try:
            with wave.open(str(path), "rb") as audio:
                if (
                    audio.getcomptype() != "NONE"
                    or audio.getframerate() != AUDIO_SAMPLE_RATE
                    or audio.getnchannels() != AUDIO_CHANNELS
                    or audio.getsampwidth() != AUDIO_SAMPLE_WIDTH
                    or audio.getnframes() != target_samples
                ):
                    raise MediaValidationError("Normalized WAV profile or sample count mismatch.")

                remaining = target_samples

                while remaining > 0:
                    self._check_cancelled(cancel_event)

                    count = min(
                        remaining,
                        READ_CHUNK_FRAMES,
                    )

                    data = audio.readframes(count)

                    expected_bytes = count * AUDIO_CHANNELS * AUDIO_SAMPLE_WIDTH

                    if len(data) != expected_bytes:
                        raise MediaValidationError("Incomplete normalized PCM sample data.")

                    if require_silence and any(data):
                        raise MediaValidationError("Generated silence contains nonzero samples.")

                    remaining -= count

        except (
            OSError,
            wave.Error,
            EOFError,
            ValueError,
            StructError,
        ) as exc:
            raise MediaValidationError(f"Unable to verify normalized WAV: {exc}") from exc

    @staticmethod
    def _publish(source: Path, target: Path) -> None:
        """Publish without replacing an existing target."""

        try:
            os.link(source, target)

        except FileExistsError as exc:
            raise OutputExistsError(f"Audio output already exists: {target}") from exc

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Audio normalization cancelled.")
