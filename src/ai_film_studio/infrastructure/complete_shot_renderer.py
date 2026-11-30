"""Local complete audiovisual shot rendering."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Protocol

from ai_film_studio.application.ports import (
    AudioNormalizer,
    VideoRenderer,
)
from ai_film_studio.domain.errors import (
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.process_runner import ProcessRunner


class CompleteShotVerifier(Protocol):
    """Verify intermediate media and stream preservation."""

    def verify(
        self,
        video_path: Path,
        audio_path: Path,
        complete_path: Path,
        *,
        shot: Shot,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Raise an exception when media verification fails."""
        ...


class FFmpegCompleteShotRenderer:
    """Compose verified video and audio into an intermediate MKV."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        video_renderer: VideoRenderer,
        audio_normalizer: AudioNormalizer,
        verifier: CompleteShotVerifier,
        *,
        timeout: float = 120.0,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._video_renderer = video_renderer
        self._audio_normalizer = audio_normalizer
        self._verifier = verifier
        self._timeout = timeout

    def render(
        self,
        shot: Shot,
        image_path: Path,
        audio_path: Path | None,
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Render, mux, verify and publish without overwriting."""

        self._check_cancelled(cancel_event)

        if shot.has_audio != (audio_path is not None):
            raise RenderError("Shot audio declaration and resolved audio path disagree.")

        target = self._validate_output(output_path)

        try:
            with TemporaryDirectory(
                prefix=".complete-shot-",
                dir=target.parent,
            ) as directory:
                workspace = Path(directory)

                video = workspace / "video.mkv"
                audio = workspace / "audio.wav"
                complete = workspace / "complete.mkv"

                self._audio_normalizer.normalize(
                    audio_path,
                    audio,
                    duration_frames=shot.frame_count,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._video_renderer.render(
                    shot,
                    image_path,
                    video,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._mux(
                    video,
                    audio,
                    complete,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._verifier.verify(
                    video,
                    audio,
                    complete,
                    shot=shot,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._publish(complete, target)

        except OSError as exc:
            raise RenderError(f"Complete shot rendering failed: {exc}") from exc

        return target

    def _mux(
        self,
        video: Path,
        audio: Path,
        output: Path,
        cancel_event: Event | None,
    ) -> None:
        """Mux verified streams without additional encoding."""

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
            str(video),
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "wav",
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
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-f",
            "matroska",
            str(output),
        ]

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
            raise RenderError(f"Complete shot muxing failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise RenderError("FFmpeg reported a complete shot muxing error.")

    @staticmethod
    def _validate_output(path: Path) -> Path:
        """Resolve a local MKV destination without creating it."""

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".mkv":
            raise RenderError("Complete shot output must be an absolute local MKV path.")

        if os.path.lexists(path):
            raise OutputExistsError(f"Complete shot output already exists: {path}")

        try:
            parent = path.parent.resolve(strict=True)

            if parent.drive.startswith("\\\\") or not parent.is_dir():
                raise RenderError(f"Invalid complete shot output directory: {parent}")

            target = parent / path.name

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Unable to resolve complete shot output: {path}") from exc

        if os.path.lexists(target):
            raise OutputExistsError(f"Complete shot output already exists: {target}")

        return target

    @staticmethod
    def _publish(source: Path, target: Path) -> None:
        """Publish an already verified file without replacement."""

        try:
            os.link(source, target)

        except FileExistsError as exc:
            raise OutputExistsError(f"Complete shot output already exists: {target}") from exc

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Complete shot rendering cancelled.")
