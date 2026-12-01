"""Compose and safely publish verified final audiovisual media."""

import logging
import os
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Protocol

from ai_film_studio.domain.errors import (
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
    UnsafePathError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)
from ai_film_studio.infrastructure.process_runner import ProcessRunner

_LOGGER = logging.getLogger(__name__)

COPY_CHUNK_BYTES = 1024 * 1024
SAMPLES_PER_FRAME = 2000
PCM_FRAME_BYTES = 4
MAX_PCM_BYTES = (2**32 - 1) - 4096


class FinalMediaVerifier(Protocol):
    """Validate source tracks and final audiovisual media."""

    def validate_sources(
        self,
        video_path: Path,
        audio_path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Require compatible and exact source timelines."""
        ...

    def verify(
        self,
        video_path: Path,
        audio_path: Path,
        final_path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify final media against the original source tracks."""
        ...


class FFmpegFinalMediaComposer:
    """Remux verified video and audio without additional encoding."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        verifier: FinalMediaVerifier,
        publisher: AtomicOutputPublisher,
        *,
        timeout: float = 120.0,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._verifier = verifier
        self._publisher = publisher
        self._timeout = timeout

    def compose(
        self,
        video_path: Path,
        audio_path: Path,
        output_path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        overwrite: bool = False,
        cancel_event: Event | None = None,
    ) -> Path:
        """Create a verified final MP4 and publish atomically."""

        self._check_cancelled(cancel_event)

        self._validate_frame_budget(expected_frames)

        target = self._publisher.prepare(
            output_path,
            overwrite=overwrite,
            cancel_event=cancel_event,
        )

        video = self._validate_source(
            video_path,
            cancel_event,
        )

        audio = self._validate_source(
            audio_path,
            cancel_event,
        )

        self._reject_alias(video, audio)
        self._reject_alias(video, target)
        self._reject_alias(audio, target)

        published: Path | None = None

        try:
            with TemporaryDirectory(
                prefix=".final-compose-",
                dir=target.parent,
            ) as directory:
                workspace = Path(directory)

                staged_video = workspace / "video.mp4"

                staged_audio = workspace / "audio.mp4"

                staged_final = workspace / "final.mp4"

                self._stage(
                    video,
                    staged_video,
                    cancel_event,
                )

                self._stage(
                    audio,
                    staged_audio,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._verifier.validate_sources(
                    staged_video,
                    staged_audio,
                    expected_frames=expected_frames,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._remux(
                    staged_video,
                    staged_audio,
                    staged_final,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._verifier.verify(
                    staged_video,
                    staged_audio,
                    staged_final,
                    expected_frames=expected_frames,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                # Revalidate the original source paths.
                video = self._validate_source(
                    video,
                    cancel_event,
                )

                audio = self._validate_source(
                    audio,
                    cancel_event,
                )

                target = self._publisher.prepare(
                    target,
                    overwrite=overwrite,
                    cancel_event=cancel_event,
                )

                self._reject_alias(video, audio)
                self._reject_alias(video, target)
                self._reject_alias(audio, target)

                self._check_cancelled(cancel_event)

                # Publication is the final commit point.
                published = self._publisher.publish(
                    staged_final,
                    target,
                    overwrite=overwrite,
                    cancel_event=cancel_event,
                )

        except OSError as exc:
            if published is None:
                raise RenderError(f"Final media filesystem failure: {exc}") from exc

            _LOGGER.warning(
                "Final output committed at %s, but workspace cleanup failed: %s",
                published,
                exc,
            )

        if published is None:
            raise RenderError("Final media composition did not publish an output.")

        return published

    @staticmethod
    def _validate_frame_budget(
        expected_frames: int,
    ) -> None:
        """Require an exact and supported presentation budget."""

        if type(expected_frames) is not int or expected_frames <= 0:
            raise RenderError("Expected frame count must be a positive integer.")

        pcm_bytes = expected_frames * SAMPLES_PER_FRAME * PCM_FRAME_BYTES

        if pcm_bytes > MAX_PCM_BYTES:
            raise RenderError("Final audio exceeds the supported WAV size.")

    def _validate_source(
        self,
        path: Path,
        cancel_event: Event | None,
    ) -> Path:
        """Reuse safe local MP4 path checks without modifying files."""

        self._check_cancelled(cancel_event)

        source = self._publisher.prepare(
            path,
            overwrite=True,
            cancel_event=cancel_event,
        )

        try:
            if not source.is_file():
                raise UnsafePathError(f"Final media source is missing: {source}")

            if source.stat().st_size <= 0:
                raise RenderError(f"Final media source is empty: {source}")

        except OSError as exc:
            raise UnsafePathError(f"Cannot inspect final media source: {source}") from exc

        return source

    @staticmethod
    def _reject_alias(
        first: Path,
        second: Path,
    ) -> None:
        """Prevent source and destination file identity conflicts."""

        if first == second:
            raise UnsafePathError("Final media paths must be distinct.")

        try:
            if os.path.samefile(first, second):
                raise UnsafePathError("Final media paths refer to the same file.")

        except FileNotFoundError:
            # An absent output is valid.
            return

        except OSError as exc:
            raise UnsafePathError("Cannot safely compare final media paths.") from exc

    def _stage(
        self,
        source: Path,
        destination: Path,
        cancel_event: Event | None,
    ) -> None:
        """Copy local media using bounded memory."""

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

        self._check_cancelled(cancel_event)

    def _remux(
        self,
        video: Path,
        audio: Path,
        destination: Path,
        cancel_event: Event | None,
    ) -> None:
        """Copy H.264 and AAC streams into the final MP4."""

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-copyts",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-i",
            str(video),
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-sn",
            "-dn",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-avoid_negative_ts",
            "disabled",
            "-use_editlist",
            "1",
            "-video_track_timescale",
            "24000",
            "-movie_timescale",
            "48000",
            "-movflags",
            "+faststart+write_colr",
            "-color_range",
            "tv",
            "-f",
            "mp4",
            str(destination),
        ]

        self._execute(
            arguments,
            cancel_event,
        )

    def _execute(
        self,
        arguments: Sequence[str],
        cancel_event: Event | None,
    ) -> None:
        """Execute the local remux process safely."""

        self._check_cancelled(cancel_event)

        try:
            result = self._runner.run(
                self._executable,
                arguments,
                timeout=self._timeout,
                cancel_event=cancel_event,
            )

        except (
            ProcessCancelledError,
            ProcessTimeoutError,
        ):
            raise

        except ProcessExecutionError as exc:
            raise RenderError(f"Final media remux failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise RenderError(f"Final media remux reported an error: {result.stderr[-4000:]}")

        self._check_cancelled(cancel_event)

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Final media composition cancelled.")
