"""Sample-accurate local PCM composition and AAC encoding."""

import hashlib
import os
import wave
from collections.abc import Sequence
from pathlib import Path
from struct import error as StructError
from tempfile import TemporaryDirectory
from threading import Event
from typing import Protocol

from ai_film_studio.application.ports import MediaProbe
from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.process_runner import ProcessRunner

SAMPLE_RATE = 48000
CHANNELS = 2
SAMPLE_WIDTH = 2
SAMPLES_PER_FRAME = 2000
PCM_FRAME_BYTES = CHANNELS * SAMPLE_WIDTH
CHUNK_FRAMES = 65536
COPY_CHUNK_BYTES = 1024 * 1024
MAX_PCM_BYTES = (2**32 - 1) - 4096
AAC_BITRATE = "192k"


class AudioCompositionVerifier(Protocol):
    """Verify the exact presentation timeline of composed AAC."""

    def verify(
        self,
        path: Path,
        *,
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate AAC metadata, packet timing and decoded samples."""
        ...


class FFmpegAudioComposer:
    """Compose ordered PCM sources and encode AAC exactly once."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        verifier: AudioCompositionVerifier,
        *,
        timeout: float = 120.0,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._probe = probe
        self._verifier = verifier
        self._timeout = timeout

    def compose(
        self,
        clips: Sequence[CompositionClip],
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Compose, verify and atomically publish audio-only MP4."""

        self._check_cancelled(cancel_event)

        ordered = tuple(clips)

        total_samples = self._target_samples(ordered)

        target = self._validate_output(output_path)

        sources = tuple(
            CompositionClip(
                self._validate_source(clip.path),
                clip.frame_count,
            )
            for clip in ordered
        )

        try:
            with TemporaryDirectory(
                prefix=".audio-compose-",
                dir=target.parent,
            ) as directory:
                workspace = Path(directory)

                pcm = workspace / "composed.wav"
                encoded = workspace / "encoded.mp4"

                self._compose_pcm(
                    sources,
                    pcm,
                    workspace,
                    total_samples,
                    profile,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._encode(
                    pcm,
                    encoded,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._verifier.verify(
                    encoded,
                    expected_samples=total_samples,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._publish(encoded, target)

        except OSError as exc:
            raise RenderError(f"Audio composition filesystem failure: {exc}") from exc

        return target

    @staticmethod
    def _target_samples(
        clips: Sequence[CompositionClip],
    ) -> int:
        """Calculate the exact PCM sample budget."""

        if not clips:
            raise RenderError("Audio composition requires at least one clip.")

        frames = sum(clip.frame_count for clip in clips)

        samples = frames * SAMPLES_PER_FRAME

        if samples <= 0:
            raise RenderError("Audio sample budget must be positive.")

        if samples * PCM_FRAME_BYTES > MAX_PCM_BYTES:
            raise RenderError("Composition exceeds the supported WAV size.")

        return samples

    def _compose_pcm(
        self,
        clips: Sequence[CompositionClip],
        destination: Path,
        workspace: Path,
        total_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None,
    ) -> None:
        """Stream exact source samples into one verified WAV master."""

        digest = hashlib.sha256()

        try:
            with wave.open(str(destination), "wb") as output:
                output.setnchannels(CHANNELS)
                output.setsampwidth(SAMPLE_WIDTH)
                output.setframerate(SAMPLE_RATE)
                output.setnframes(total_samples)

                for clip in clips:
                    self._check_cancelled(cancel_event)

                    # Reuse one staging pair to limit temporary
                    # disk usage to one source clip at a time.
                    staged = workspace / "source.mkv"
                    extracted = workspace / "source.wav"

                    self._stage(
                        clip.path,
                        staged,
                        cancel_event,
                    )

                    self._validate_source_media(
                        staged,
                        clip.frame_count,
                        profile,
                        cancel_event,
                    )

                    self._extract(
                        staged,
                        extracted,
                        cancel_event,
                    )

                    expected = clip.frame_count * SAMPLES_PER_FRAME

                    with wave.open(str(extracted), "rb") as audio:
                        self._validate_pcm(
                            audio,
                            expected,
                        )

                        remaining = expected

                        while remaining:
                            self._check_cancelled(cancel_event)

                            count = min(
                                remaining,
                                CHUNK_FRAMES,
                            )

                            data = audio.readframes(count)

                            if len(data) != count * PCM_FRAME_BYTES:
                                raise MediaValidationError("Truncated source PCM data.")

                            digest.update(data)

                            output.writeframesraw(data)

                            remaining -= count

                        if audio.readframes(1):
                            raise MediaValidationError("Unexpected extra source PCM data.")

                    extracted.unlink()
                    staged.unlink()

            self._check_cancelled(cancel_event)

            actual_digest = self._pcm_signature(
                destination,
                total_samples,
                cancel_event,
            )

            if actual_digest != digest.hexdigest():
                raise MediaValidationError("Composed PCM master content mismatch.")

        except (
            wave.Error,
            EOFError,
            ValueError,
            StructError,
        ) as exc:
            raise MediaValidationError(f"Invalid PCM composition data: {exc}") from exc

    def _stage(
        self,
        source: Path,
        destination: Path,
        cancel_event: Event | None,
    ) -> None:
        """Copy an authorized source into the isolated workspace."""

        with (
            source.open("rb") as input_file,
            destination.open("xb") as output_file,
        ):
            while True:
                self._check_cancelled(cancel_event)

                chunk = input_file.read(COPY_CHUNK_BYTES)

                if not chunk:
                    break

                output_file.write(chunk)

    def _validate_source_media(
        self,
        source: Path,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None,
    ) -> None:
        """Check the normalized intermediate stream profile."""

        self._check_cancelled(cancel_event)

        metadata = self._probe.inspect(
            source,
            count_frames=True,
            cancel_event=cancel_event,
        )

        if (
            "matroska" not in metadata.format_names
            or metadata.stream_count != 2
            or len(metadata.video_streams) != 1
            or len(metadata.audio_streams) != 1
        ):
            raise MediaValidationError("Expected a complete Matroska intermediate.")

        video = metadata.video_streams[0]
        audio = metadata.audio_streams[0]

        if (
            video.codec_name != profile.video_codec
            or video.width != profile.width
            or video.height != profile.height
            or video.pixel_format != profile.pixel_format
            or video.average_frame_rate != profile.fps
            or video.counted_frame_count != expected_frames
        ):
            raise MediaValidationError("Unexpected intermediate video profile.")

        if (
            audio.codec_name != "pcm_s16le"
            or audio.sample_rate != profile.audio_sample_rate
            or audio.channels != profile.audio_channels
            or audio.channel_layout not in (None, "stereo")
        ):
            raise MediaValidationError("Unexpected intermediate PCM profile.")

    def _extract(
        self,
        source: Path,
        destination: Path,
        cancel_event: Event | None,
    ) -> None:
        """Extract PCM without resampling or re-encoding."""

        arguments = [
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
            "copy",
            "-vn",
            "-sn",
            "-dn",
            "-map_metadata",
            "-1",
            "-f",
            "wav",
            str(destination),
        ]

        self._execute(
            arguments,
            cancel_event,
            stage="PCM extraction",
        )

    def _encode(
        self,
        source: Path,
        destination: Path,
        cancel_event: Event | None,
    ) -> None:
        """Encode the entire verified PCM timeline once."""

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "wav",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-c:a",
            "aac",
            "-profile:a",
            "aac_low",
            "-b:a",
            AAC_BITRATE,
            "-vn",
            "-sn",
            "-dn",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-movie_timescale",
            "48000",
            "-use_editlist",
            "1",
            "-avoid_negative_ts",
            "disabled",
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(destination),
        ]

        self._execute(
            arguments,
            cancel_event,
            stage="AAC encoding",
        )

    @staticmethod
    def _validate_pcm(
        audio: wave.Wave_read,
        expected_samples: int,
    ) -> None:
        """Require exact normalized PCM dimensions."""

        if (
            audio.getcomptype() != "NONE"
            or audio.getframerate() != SAMPLE_RATE
            or audio.getnchannels() != CHANNELS
            or audio.getsampwidth() != SAMPLE_WIDTH
            or audio.getnframes() != expected_samples
        ):
            raise MediaValidationError("PCM profile or sample count mismatch.")

    def _pcm_signature(
        self,
        path: Path,
        expected_samples: int,
        cancel_event: Event | None,
    ) -> str:
        """Hash verified PCM bytes using bounded memory."""

        digest = hashlib.sha256()

        with wave.open(str(path), "rb") as audio:
            self._validate_pcm(
                audio,
                expected_samples,
            )

            remaining = expected_samples

            while remaining:
                self._check_cancelled(cancel_event)

                count = min(
                    remaining,
                    CHUNK_FRAMES,
                )

                data = audio.readframes(count)

                if len(data) != count * PCM_FRAME_BYTES:
                    raise MediaValidationError("Truncated composed PCM data.")

                digest.update(data)

                remaining -= count

            if audio.readframes(1):
                raise MediaValidationError("Unexpected extra composed PCM data.")

        return digest.hexdigest()

    def _execute(
        self,
        arguments: Sequence[str],
        cancel_event: Event | None,
        *,
        stage: str,
    ) -> None:
        """Execute local FFmpeg and reject error-level diagnostics."""

        self._check_cancelled(cancel_event)

        try:
            result = self._runner.run(
                self._executable,
                arguments,
                timeout=self._timeout,
                cancel_event=cancel_event,
            )

        except (ProcessCancelledError, ProcessTimeoutError):
            raise

        except ProcessExecutionError as exc:
            raise RenderError(f"{stage} failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise RenderError(f"{stage} reported an error: {result.stderr[-4000:]}")

        self._check_cancelled(cancel_event)

    @staticmethod
    def _validate_source(path: Path) -> Path:
        """Resolve an authorized local MKV input."""

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".mkv":
            raise RenderError("Audio composition input must be a local MKV path.")

        try:
            source = path.resolve(strict=True)

            if (
                source.drive.startswith("\\\\")
                or source.suffix.lower() != ".mkv"
                or not source.is_file()
            ):
                raise RenderError(f"Invalid audio composition source: {path}")

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Unable to resolve audio composition source: {path}") from exc

        return source

    @staticmethod
    def _validate_output(path: Path) -> Path:
        """Resolve a local MP4 target without overwriting."""

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".mp4":
            raise RenderError("Audio composition output must be a local MP4 path.")

        if os.path.lexists(path):
            raise OutputExistsError(f"Audio composition output already exists: {path}")

        try:
            parent = path.parent.resolve(strict=True)

            if parent.drive.startswith("\\\\") or not parent.is_dir():
                raise RenderError(f"Invalid audio output directory: {parent}")

            target = parent / path.name

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Unable to resolve audio output: {path}") from exc

        if os.path.lexists(target):
            raise OutputExistsError(f"Audio composition output already exists: {target}")

        return target

    @staticmethod
    def _publish(source: Path, target: Path) -> None:
        """Publish verified audio atomically without replacement."""

        try:
            os.link(source, target)

        except FileExistsError as exc:
            raise OutputExistsError(f"Audio composition output already exists: {target}") from exc

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Audio composition cancelled.")
