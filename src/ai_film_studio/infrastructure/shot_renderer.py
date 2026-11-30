"""Render normalized video-only shot intermediates."""

import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from ai_film_studio.application.ports import (
    MediaDecodeValidator,
    MediaProbe,
)
from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.errors import (
    MediaValidationError,
    OutputExistsError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.media import MediaMetadata
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.process_runner import ProcessRunner

DEFAULT_RENDER_TIMEOUT = 120.0

_IMAGE_EXTENSIONS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
    }
)


class FFmpegShotRenderer:
    """Render and verify local video-only shot intermediates."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        decoder: MediaDecodeValidator,
        *,
        timeout: float = DEFAULT_RENDER_TIMEOUT,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._probe = probe
        self._decoder = decoder
        self._timeout = timeout

    def render(
        self,
        shot: Shot,
        image_path: Path,
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Render and verify a video-only intermediate."""
        if shot.camera_motion not in (
            CameraMotion.STATIC,
            CameraMotion.ZOOM_IN,
            CameraMotion.ZOOM_OUT,
            CameraMotion.PAN_LEFT,
            CameraMotion.PAN_RIGHT,
        ):
            raise RenderError(f"Unsupported camera motion: {shot.camera_motion}")

        self._check_cancelled(cancel_event)

        source = self._validate_image_path(image_path)
        target = self._validate_output_path(output_path)

        try:
            with TemporaryDirectory(
                prefix=".shot-render-",
                dir=target.parent,
            ) as temporary_directory:
                workspace = Path(temporary_directory)
                temporary_path = workspace / "shot.mkv"

                staged_image = workspace / ("input" + source.suffix.lower())

                shutil.copyfile(source, staged_image)

                arguments = self._build_arguments(
                    shot,
                    staged_image,
                    temporary_path,
                    profile,
                )

                self._execute(
                    arguments,
                    cancel_event,
                )

                self._check_cancelled(cancel_event)

                metadata = self._probe.inspect(
                    temporary_path,
                    count_frames=True,
                    cancel_event=cancel_event,
                )

                self._verify_metadata(
                    metadata,
                    shot,
                    profile,
                )

                self._decoder.validate(
                    temporary_path,
                    cancel_event=cancel_event,
                )

                self._check_cancelled(cancel_event)

                self._publish(
                    temporary_path,
                    target,
                )

        except OSError as exc:
            raise RenderError(f"Shot rendering filesystem failure: {target}") from exc

        return target

    def _build_arguments(
        self,
        shot: Shot,
        image_path: Path,
        output_path: Path,
        profile: OutputProfile,
    ) -> list[str]:
        """Build deterministic shot rendering arguments."""
        video_filter = self._build_video_filter(
            shot,
            profile,
        )

        animated = shot.camera_motion != CameraMotion.STATIC and shot.frame_count > 1

        input_format = "png_pipe" if image_path.suffix.lower() == ".png" else "jpeg_pipe"

        return [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            input_format,
            "-f",
            input_format,
            "-loop",
            "0" if animated else "1",
            "-framerate",
            str(profile.fps),
            "-i",
            str(image_path),
            "-map",
            "0:v:0",
            "-vf",
            video_filter,
            "-frames:v",
            str(shot.frame_count),
            "-c:v",
            profile.video_encoder,
            "-preset",
            profile.preset,
            "-crf",
            str(profile.crf),
            "-pix_fmt",
            profile.pixel_format,
            "-color_range",
            "tv",
            "-an",
            "-sn",
            "-dn",
            "-f",
            "matroska",
            str(output_path),
        ]

    def _build_video_filter(
        self,
        shot: Shot,
        profile: OutputProfile,
    ) -> str:
        """Build normalized static or animated video filters."""
        width = profile.width
        height = profile.height

        if shot.camera_motion == CameraMotion.STATIC or shot.frame_count == 1:
            return (
                f"crop=w='max(1,min(iw,ih*{width}/{height}))':"
                f"h='max(1,min(ih,iw*{height}/{width}))':"
                "exact=1,"
                f"scale={width}:{height}:"
                "force_original_aspect_ratio=increase:"
                "force_divisible_by=2:"
                "flags=lanczos:out_range=tv,"
                f"crop={width}:{height},"
                "setsar=1,"
                f"format={profile.pixel_format},"
                "setparams=range=tv"
            )

        if shot.camera_motion not in (
            CameraMotion.ZOOM_IN,
            CameraMotion.ZOOM_OUT,
            CameraMotion.PAN_LEFT,
            CameraMotion.PAN_RIGHT,
        ):
            raise RenderError(f"Unsupported camera motion: {shot.camera_motion}")

        working_width = width * 4
        working_height = height * 4

        progress = f"(on/{shot.frame_count - 1})"
        eased = f"({progress}*{progress}*(3-2*{progress}))"

        x_expression = "iw/2-iw/zoom/2"
        y_expression = "ih/2-ih/zoom/2"

        if shot.camera_motion == CameraMotion.ZOOM_IN:
            expression = f"1+0.15*{eased}"

        elif shot.camera_motion == CameraMotion.ZOOM_OUT:
            expression = f"1.15-0.15*{eased}"

        elif shot.camera_motion == CameraMotion.PAN_LEFT:
            expression = "1.15"
            x_expression = f"(iw-iw/zoom)*(1-{eased})"

        elif shot.camera_motion == CameraMotion.PAN_RIGHT:
            expression = "1.15"
            x_expression = f"(iw-iw/zoom)*{eased}"

        else:
            raise RenderError(f"Unsupported camera motion: {shot.camera_motion}")

        return (
            f"crop=w='max(1,min(iw,ih*{width}/{height}))':"
            f"h='max(1,min(ih,iw*{height}/{width}))':"
            "exact=1,"
            f"scale={working_width}:{working_height}:"
            "force_original_aspect_ratio=increase:"
            "force_divisible_by=2:"
            "flags=lanczos:out_range=tv,"
            f"crop={working_width}:{working_height},"
            "setsar=1,"
            f"format={profile.pixel_format},"
            f"zoompan=z='{expression}':"
            f"x='{x_expression}':"
            f"y='{y_expression}':"
            f"d={shot.frame_count}:"
            f"s={width}x{height}:"
            f"fps={profile.fps},"
            "setsar=1,"
            f"format={profile.pixel_format},"
            "setparams=range=tv"
        )

    def _execute(
        self,
        arguments: list[str],
        cancel_event: Event | None,
    ) -> None:
        """Execute FFmpeg and preserve process-control errors."""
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
            raise RenderError(f"FFmpeg shot rendering failed: {exc}") from exc

        if result.returncode != 0:
            raise RenderError(f"FFmpeg exited with code {result.returncode}.")

        if result.stderr.strip():
            raise RenderError(f"FFmpeg rendering errors: {result.stderr[-4000:]}")

    def _verify_metadata(
        self,
        metadata: MediaMetadata,
        shot: Shot,
        profile: OutputProfile,
    ) -> None:
        """Verify the normalized video-only intermediate."""
        if "matroska" not in metadata.format_names:
            raise MediaValidationError("Expected a Matroska intermediate.")

        if metadata.stream_count != 1 or len(metadata.video_streams) != 1:
            raise MediaValidationError("Expected exactly one video stream.")

        video = metadata.video_streams[0]

        checks = (
            ("codec", video.codec_name, profile.video_codec),
            ("width", video.width, profile.width),
            ("height", video.height, profile.height),
            (
                "pixel format",
                video.pixel_format,
                profile.pixel_format,
            ),
            (
                "frame rate",
                video.average_frame_rate,
                profile.fps,
            ),
            (
                "frame count",
                video.counted_frame_count,
                shot.frame_count,
            ),
        )

        for field, actual, expected in checks:
            if actual != expected:
                raise MediaValidationError(
                    f"Invalid rendered {field}: expected {expected}, received {actual}."
                )

    def _validate_image_path(self, path: Path) -> Path:
        """Require a resolved local image file."""
        if not path.is_absolute():
            raise RenderError("Image path must be absolute.")

        if path.drive.startswith("\\\\"):
            raise RenderError("Network and device image paths are unsupported.")

        try:
            resolved = path.resolve(strict=True)

            if resolved.drive.startswith("\\\\"):
                raise RenderError("Resolved network image path is unsupported.")

            if not resolved.is_file():
                raise RenderError("Image path is not a file.")

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Invalid image path: {path}") from exc

        if resolved.suffix.lower() not in _IMAGE_EXTENSIONS:
            raise RenderError(f"Unsupported image extension: {resolved}")

        return resolved

    def _validate_output_path(self, path: Path) -> Path:
        """Require a new MKV path in an existing local directory."""
        if not path.is_absolute():
            raise RenderError("Output path must be absolute.")

        if path.drive.startswith("\\\\"):
            raise RenderError("Network and device output paths are unsupported.")

        if path.suffix.lower() != ".mkv":
            raise RenderError("Intermediate output must use the MKV extension.")

        if os.path.lexists(path):
            raise OutputExistsError(f"Output already exists: {path}")

        try:
            parent = path.parent.resolve(strict=True)

            if parent.drive.startswith("\\\\"):
                raise RenderError("Resolved network output path is unsupported.")

            if not parent.is_dir():
                raise RenderError("Output parent is not a directory.")

        except (OSError, RuntimeError, ValueError) as exc:
            raise RenderError(f"Invalid output directory: {path.parent}") from exc

        target = parent / path.name

        if os.path.lexists(target):
            raise OutputExistsError(f"Output already exists: {target}")

        return target

    def _publish(
        self,
        source: Path,
        target: Path,
    ) -> None:
        """Publish a verified file without replacing an existing file."""
        try:
            os.link(source, target)
        except FileExistsError as exc:
            raise OutputExistsError(f"Output already exists: {target}") from exc

    def _check_cancelled(
        self,
        cancel_event: Event | None,
    ) -> None:
        """Stop before rendering or publishing when cancelled."""
        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Shot rendering cancelled.")
