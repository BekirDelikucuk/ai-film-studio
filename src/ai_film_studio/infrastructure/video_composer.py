"""Local ordered video composition using FFmpeg stream copy."""

import os
import re
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import Protocol

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.process_runner import ProcessRunner

VIDEO_TIMESCALE = 24000
FRAME_TICKS = 1000
FPS = 24
COPY_CHUNK_SIZE = 1024 * 1024

PCM_LAYOUT_WARNING = re.compile(
    r"\[aist#0:1/pcm_s16le @ [0-9a-fA-Fx]+\] "
    r"Guessed Channel Layout: stereo"
)


class VideoCompositionVerifier(Protocol):
    """Verify source compatibility, timing and composed video."""

    def validate_sources(
        self,
        clips: Sequence[CompositionClip],
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate staged intermediate clips."""
        ...

    def validate_uncorrected(
        self,
        path: Path,
        *,
        total_frames: int,
        cancel_event: Event | None = None,
    ) -> None:
        """Reject unsafe timestamp correction assumptions."""
        ...

    def verify(
        self,
        clips: Sequence[CompositionClip],
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify final timing, profile and ordered decoded content."""
        ...


class FFmpegVideoComposer:
    """Compose verified MKV clips without video re-encoding."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        verifier: VideoCompositionVerifier,
        *,
        timeout: float = 120.0,
    ) -> None:
        self._executable = executable
        self._runner = runner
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
        """Compose, verify and atomically publish a video-only MP4."""

        self._check_cancelled(cancel_event)

        ordered = tuple(clips)

        if not ordered:
            raise RenderError("Video composition requires at least one clip.")

        target = self._validate_output(output_path)

        try:
            sources = tuple(
                CompositionClip(
                    self._validate_source(clip.path),
                    clip.frame_count,
                )
                for clip in ordered
            )

            with TemporaryDirectory(
                prefix=".video-compose-",
                dir=target.parent,
            ) as directory:
                workspace = Path(directory)

                staged = self._stage(sources, workspace, cancel_event)

                self._check_cancelled(cancel_event)

                self._verifier.validate_sources(
                    staged,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                manifest = self._write_manifest(staged, workspace, cancel_event)

                uncorrected = workspace / "uncorrected.mp4"
                corrected = workspace / "corrected.mp4"

                self._concat(
                    manifest,
                    uncorrected,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._verifier.validate_uncorrected(
                    uncorrected,
                    total_frames=sum(clip.frame_count for clip in staged),
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._correct(
                    uncorrected,
                    corrected,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._verifier.verify(
                    staged,
                    corrected,
                    profile=profile,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._publish(corrected, target)

        except OSError as exc:
            raise RenderError(f"Video composition filesystem failure: {exc}") from exc

        return target

    def _stage(
        self,
        clips: Sequence[CompositionClip],
        workspace: Path,
        cancel_event: Event | None,
    ) -> tuple[CompositionClip, ...]:
        """Copy source media under generated local filenames."""

        staged: list[CompositionClip] = []

        for index, clip in enumerate(clips):
            self._check_cancelled(cancel_event)

            destination = workspace / f"shot-{index:06d}.mkv"

            with (
                clip.path.open("rb") as source,
                destination.open("xb") as output,
            ):
                while True:
                    self._check_cancelled(cancel_event)

                    chunk = source.read(COPY_CHUNK_SIZE)

                    if not chunk:
                        break

                    output.write(chunk)

            staged.append(
                CompositionClip(
                    destination,
                    clip.frame_count,
                )
            )

        return tuple(staged)

    @staticmethod
    def _round_microseconds(frames: int) -> int:
        """Round an exact cumulative frame boundary to microseconds."""

        return (frames * 1_000_000 + FPS // 2) // FPS

    def _write_manifest(
        self,
        clips: Sequence[CompositionClip],
        workspace: Path,
        cancel_event: Event | None,
    ) -> Path:
        """Generate a safe FFconcat manifest with explicit durations."""

        cumulative = 0
        manifest = workspace / "shots.ffconcat"

        with manifest.open(
            "x",
            encoding="ascii",
            newline="\n",
        ) as output:
            output.write("ffconcat version 1.0\n")

            for index, clip in enumerate(clips):
                self._check_cancelled(cancel_event)

                expected_name = f"shot-{index:06d}.mkv"

                if clip.path != workspace / expected_name:
                    raise RenderError("Unexpected staged composition path.")

                start = self._round_microseconds(cumulative)

                cumulative += clip.frame_count

                end = self._round_microseconds(cumulative)

                seconds, micros = divmod(
                    end - start,
                    1_000_000,
                )

                output.write(f"file '{expected_name}'\nduration {seconds}.{micros:06d}\n")

        return manifest

    def _concat(
        self,
        manifest: Path,
        output: Path,
        cancel_event: Event | None,
    ) -> None:
        """Perform ordered H.264 stream-copy concatenation."""

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "warning",
            "-xerror",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "concat,matroska",
            "-f",
            "concat",
            "-safe",
            "1",
            "-auto_convert",
            "1",
            "-i",
            str(manifest),
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
            "-an",
            "-sn",
            "-dn",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-video_track_timescale",
            str(VIDEO_TIMESCALE),
            "-movie_timescale",
            str(VIDEO_TIMESCALE),
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(output),
        ]

        self._execute(
            arguments,
            cancel_event,
            stage="Video concatenation",
            allow_pcm_layout_warning=True,
        )

    def _correct(
        self,
        source: Path,
        output: Path,
        cancel_event: Event | None,
    ) -> None:
        """Correct CFR timestamps and signal limited color range."""

        filters = (
            "setts="
            f"pts=round(PTS/{FRAME_TICKS})*{FRAME_TICKS}:"
            f"dts=round(DTS/{FRAME_TICKS})*{FRAME_TICKS}:"
            f"duration={FRAME_TICKS}"
        )

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "warning",
            "-xerror",
            "-n",
            "-copyts",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
            "-bsf:v",
            filters,
            "-color_range",
            "tv",
            "-an",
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
            str(VIDEO_TIMESCALE),
            "-movie_timescale",
            str(VIDEO_TIMESCALE),
            "-movflags",
            "+faststart+write_colr",
            "-f",
            "mp4",
            str(output),
        ]

        self._execute(
            arguments,
            cancel_event,
            stage="Video timestamp correction",
        )

    def _execute(
        self,
        arguments: Sequence[str],
        cancel_event: Event | None,
        *,
        stage: str,
        allow_pcm_layout_warning: bool = False,
    ) -> None:
        """Execute a local FFmpeg stage with strict warning handling."""

        self._check_cancelled(cancel_event)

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
            raise RenderError(f"{stage} failed: {exc}") from exc

        if result.returncode != 0:
            raise RenderError(
                f"{stage} exited with code {result.returncode}: {result.stderr[-4000:]}"
            )

        unexpected: list[str] = []

        for line in result.stderr.splitlines():
            line = line.strip()

            if not line:
                continue

            if allow_pcm_layout_warning and PCM_LAYOUT_WARNING.fullmatch(line):
                continue

            unexpected.append(line)

        if unexpected:
            details = "\n".join(unexpected)[-4000:]

            raise RenderError(f"{stage} reported unexpected diagnostics: {details}")

        self._check_cancelled(cancel_event)

    @staticmethod
    def _validate_source(path: Path) -> Path:
        """Validate an authorized local MKV source path."""

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".mkv":
            raise RenderError("Composition input must be an absolute local MKV path.")

        try:
            source = path.resolve(strict=True)

            if (
                source.drive.startswith("\\\\")
                or source.suffix.lower() != ".mkv"
                or not source.is_file()
            ):
                raise RenderError(f"Invalid composition source: {source}")

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Unable to resolve composition source: {path}") from exc

        return source

    @staticmethod
    def _validate_output(path: Path) -> Path:
        """Resolve a local MP4 destination without replacing files."""

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".mp4":
            raise RenderError("Composition output must be an absolute local MP4 path.")

        if os.path.lexists(path):
            raise OutputExistsError(f"Composition output already exists: {path}")

        try:
            parent = path.parent.resolve(strict=True)

            if parent.drive.startswith("\\\\") or not parent.is_dir():
                raise RenderError(f"Invalid composition output directory: {parent}")

            target = parent / path.name

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Unable to resolve composition output: {path}") from exc

        if os.path.lexists(target):
            raise OutputExistsError(f"Composition output already exists: {target}")

        return target

    @staticmethod
    def _publish(source: Path, target: Path) -> None:
        """Atomically publish verified media without replacement."""

        try:
            os.link(source, target)

        except FileExistsError as exc:
            raise OutputExistsError(f"Composition output already exists: {target}") from exc

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Video composition cancelled.")
