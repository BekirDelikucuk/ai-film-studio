"""Strict verification for ordered local video composition."""

import json
import re
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from threading import Event
from typing import Any

from ai_film_studio.application.ports import (
    MediaDecodeValidator,
    MediaProbe,
)
from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.process_runner import ProcessRunner

VIDEO_TIMESCALE = 24000
FRAME_TICKS = 1000
MAX_PREFLIGHT_ERROR_TICKS = 24

SHA256_PATTERN = re.compile(r"[0-9a-fA-F]{64}")


class FFmpegVideoCompositionVerifier:
    """Validate sources, timestamps and ordered decoded video content."""

    def __init__(
        self,
        ffmpeg: Path,
        ffprobe: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        decoder: MediaDecodeValidator,
        *,
        probe_timeout: float = 120.0,
        process_timeout: float = 120.0,
    ) -> None:
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe
        self._runner = runner
        self._probe = probe
        self._decoder = decoder
        self._probe_timeout = probe_timeout
        self._process_timeout = process_timeout

    def validate_sources(
        self,
        clips: Sequence[CompositionClip],
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate normalized intermediate source media."""

        self._check_cancelled(cancel_event)

        self._require(
            bool(clips),
            "Composition source sequence cannot be empty.",
        )

        for clip in clips:
            self._check_cancelled(cancel_event)

            metadata = self._probe.inspect(
                clip.path,
                cancel_event=cancel_event,
            )

            self._require(
                "matroska" in metadata.format_names
                and metadata.stream_count == 2
                and len(metadata.video_streams) == 1
                and len(metadata.audio_streams) == 1,
                f"Invalid intermediate container: {clip.path}",
            )

            audio = metadata.audio_streams[0]

            self._require(
                audio.codec_name == "pcm_s16le"
                and audio.sample_rate == profile.audio_sample_rate
                and audio.channels == profile.audio_channels
                and audio.channel_layout in (None, "stereo"),
                f"Invalid intermediate PCM profile: {clip.path}",
            )

            stream, packets = self._inspect_video(
                clip.path,
                cancel_event,
            )

            self._validate_profile(
                stream,
                profile,
                clip.frame_count,
            )

            self._require(
                self._fraction(stream.get("time_base")) == Fraction(1, 1000),
                "Unexpected source video time base.",
            )

            self._require(
                len(packets) == clip.frame_count,
                "Unexpected source video packet count.",
            )

            self._require(
                "K" in str(packets[0].get("flags", "")),
                "Intermediate must begin with a keyframe.",
            )

            pts = sorted(self._integer(packet.get("pts")) for packet in packets)

            for index, timestamp in enumerate(pts):
                self._check_cancelled(cancel_event)

                actual = Fraction(timestamp, 1000)
                expected = Fraction(index, profile.fps)

                self._require(
                    abs(actual - expected) <= Fraction(1, 2000),
                    "Intermediate video timestamp exceeds tolerance.",
                )

            self._decoder.validate(
                clip.path,
                cancel_event=cancel_event,
            )

        self._check_cancelled(cancel_event)

    def validate_uncorrected(
        self,
        path: Path,
        *,
        total_frames: int,
        cancel_event: Event | None = None,
    ) -> None:
        """Ensure timestamp correction is safe before applying it."""

        self._check_cancelled(cancel_event)

        self._require(
            type(total_frames) is int and total_frames > 0,
            "Expected frame count must be a positive integer.",
        )

        stream, packets = self._inspect_video(
            path,
            cancel_event,
        )

        self._require(
            self._fraction(stream.get("time_base")) == Fraction(1, VIDEO_TIMESCALE),
            "Unexpected uncorrected video time base.",
        )

        self._require(
            self._integer(stream.get("nb_read_frames")) == total_frames
            and len(packets) == total_frames,
            "Uncorrected composition frame count mismatch.",
        )

        pts_values: list[int] = []
        dts_values: list[int] = []

        for packet in packets:
            self._check_cancelled(cancel_event)

            pts = self._integer(packet.get("pts"))
            dts = self._integer(packet.get("dts"))

            aligned_pts = self._align_timestamp(pts)
            aligned_dts = self._align_timestamp(dts)

            self._require(
                abs(pts - aligned_pts) <= MAX_PREFLIGHT_ERROR_TICKS,
                "Unsafe presentation timestamp correction.",
            )

            self._require(
                abs(dts - aligned_dts) <= MAX_PREFLIGHT_ERROR_TICKS,
                "Unsafe decoding timestamp correction.",
            )

            self._require(
                aligned_dts <= aligned_pts,
                "Corrected DTS would exceed PTS.",
            )

            pts_values.append(aligned_pts)
            dts_values.append(aligned_dts)

        self._require(
            sorted(pts_values) == [index * FRAME_TICKS for index in range(total_frames)],
            "Uncorrected presentation timeline cannot be aligned safely.",
        )

        self._require(
            all(
                current > previous
                for previous, current in zip(dts_values, dts_values[1:], strict=False)
            ),
            "Timestamp correction would produce non-monotonic DTS.",
        )

        self._check_cancelled(cancel_event)

    def verify(
        self,
        clips: Sequence[CompositionClip],
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify exact output timing and ordered decoded frame equality."""

        self._check_cancelled(cancel_event)

        total_frames = sum(clip.frame_count for clip in clips)

        self._require(
            total_frames > 0,
            "Composition requires at least one frame.",
        )

        metadata = self._probe.inspect(
            output_path,
            cancel_event=cancel_event,
        )

        self._require(
            "mp4" in metadata.format_names
            and metadata.stream_count == 1
            and len(metadata.video_streams) == 1,
            "Composition must contain exactly one MP4 video stream.",
        )

        stream, packets = self._inspect_video(
            output_path,
            cancel_event,
        )

        self._validate_profile(
            stream,
            profile,
            total_frames,
        )

        self._validate_exact_timeline(
            stream,
            packets,
            total_frames,
            cancel_event,
        )

        expected_hashes: list[str] = []

        for clip in clips:
            self._check_cancelled(cancel_event)

            hashes = self._decoded_frame_hashes(
                clip.path,
                cancel_event,
            )

            self._require(
                len(hashes) == clip.frame_count,
                f"Source decoded frame count mismatch: {clip.path}",
            )

            expected_hashes.extend(hashes)

        actual_hashes = self._decoded_frame_hashes(
            output_path,
            cancel_event,
        )

        self._require(
            len(actual_hashes) == total_frames,
            "Composed decoded frame count mismatch.",
        )

        for index, (expected, actual) in enumerate(
            zip(
                expected_hashes,
                actual_hashes,
                strict=True,
            )
        ):
            self._check_cancelled(cancel_event)

            self._require(
                actual == expected,
                f"Decoded video content mismatch at frame {index}.",
            )

        self._decoder.validate(
            output_path,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

    def _validate_profile(
        self,
        stream: dict[str, Any],
        profile: OutputProfile,
        expected_frames: int,
    ) -> None:

        self._require(
            stream.get("codec_name") == profile.video_codec
            and self._integer(stream.get("width")) == profile.width
            and self._integer(stream.get("height")) == profile.height
            and stream.get("pix_fmt") == profile.pixel_format
            and stream.get("sample_aspect_ratio") == "1:1"
            and stream.get("color_range") == "tv",
            "Video composition profile mismatch.",
        )

        self._require(
            self._fraction(stream.get("avg_frame_rate")) == profile.fps,
            "Video frame rate must be exactly 24 FPS.",
        )

        self._require(
            self._integer(stream.get("nb_read_frames")) == expected_frames,
            "Video frame count mismatch.",
        )

    def _validate_exact_timeline(
        self,
        stream: dict[str, Any],
        packets: list[dict[str, Any]],
        expected_frames: int,
        cancel_event: Event | None,
    ) -> None:

        self._require(
            self._fraction(stream.get("time_base")) == Fraction(1, VIDEO_TIMESCALE),
            "Unexpected final video time base.",
        )

        self._require(
            self._integer(stream.get("duration_ts")) == expected_frames * FRAME_TICKS,
            "Final video track duration mismatch.",
        )

        self._require(
            len(packets) == expected_frames,
            "Final video packet count mismatch.",
        )

        pts_values: list[int] = []
        previous_dts: int | None = None

        for packet in packets:
            self._check_cancelled(cancel_event)

            pts = self._integer(packet.get("pts"))
            dts = self._integer(packet.get("dts"))
            duration = self._integer(packet.get("duration"))

            self._require(
                duration == FRAME_TICKS,
                "Final video packet duration mismatch.",
            )

            self._require(
                pts % FRAME_TICKS == 0 and dts % FRAME_TICKS == 0,
                "Final timestamps are not on the frame grid.",
            )

            self._require(
                dts <= pts,
                "Final DTS exceeds PTS.",
            )

            self._require(
                previous_dts is None or dts > previous_dts,
                "Final DTS must be strictly increasing.",
            )

            pts_values.append(pts)
            previous_dts = dts

        self._require(
            sorted(pts_values) == [index * FRAME_TICKS for index in range(expected_frames)],
            "Final presentation timestamps are not exact CFR.",
        )

        self._check_cancelled(cancel_event)

    def _inspect_video(
        self,
        path: Path,
        cancel_event: Event | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:

        container = self._container(path)

        arguments = [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            container,
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_streams",
            "-show_packets",
            "-show_entries",
            (
                "stream=codec_name,width,height,pix_fmt,"
                "sample_aspect_ratio,color_range,"
                "avg_frame_rate,time_base,nb_read_frames,"
                "duration_ts:"
                "packet=pts,dts,duration,flags"
            ),
            "-of",
            "json",
            "-i",
            str(path),
        ]

        raw = self._execute(
            self._ffprobe,
            arguments,
            timeout=self._probe_timeout,
            cancel_event=cancel_event,
        )

        try:
            payload = json.loads(
                raw,
                parse_constant=self._reject_constant,
                object_pairs_hook=self._unique_object,
            )

            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object.")

            streams = payload.get("streams")
            packets = payload.get("packets")

            if (
                not isinstance(streams, list)
                or len(streams) != 1
                or not isinstance(streams[0], dict)
                or not isinstance(packets, list)
                or not packets
            ):
                raise ValueError("Invalid video streams or packet structure.")

            for packet in packets:
                self._check_cancelled(cancel_event)

                if not isinstance(packet, dict):
                    raise ValueError("Invalid video packet.")

            stream: dict[str, Any] = streams[0]
            typed_packets: list[dict[str, Any]] = packets

            return stream, typed_packets

        except (ValueError, RecursionError) as exc:
            raise MediaValidationError(f"Invalid composition probe JSON: {exc}") from exc

    def _decoded_frame_hashes(
        self,
        path: Path,
        cancel_event: Event | None,
    ) -> list[str]:

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-err_detect",
            "explode",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            self._container(path),
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-an",
            "-sn",
            "-dn",
            "-fps_mode",
            "passthrough",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "rawvideo",
            "-threads:v",
            "1",
            "-f",
            "framehash",
            "-hash",
            "sha256",
            "-",
        ]

        raw = self._execute(
            self._ffmpeg,
            arguments,
            timeout=self._process_timeout,
            cancel_event=cancel_event,
        )

        hashes: list[str] = []

        for line in raw.splitlines():
            self._check_cancelled(cancel_event)

            line = line.strip()

            if not line or line.startswith("#"):
                continue

            fields = line.split(",")

            self._require(
                len(fields) == 6,
                "Invalid decoded frame hash record.",
            )

            digest = fields[-1].strip()

            self._require(
                SHA256_PATTERN.fullmatch(digest) is not None,
                "Invalid decoded SHA-256 frame hash.",
            )

            hashes.append(digest.lower())

        self._require(
            bool(hashes),
            "No decoded video frame hashes were produced.",
        )

        return hashes

    def _execute(
        self,
        executable: Path,
        arguments: Sequence[str],
        *,
        timeout: float,
        cancel_event: Event | None,
    ) -> str:

        self._check_cancelled(cancel_event)

        try:
            result = self._runner.run(
                executable,
                arguments,
                timeout=timeout,
                cancel_event=cancel_event,
            )

        except (ProcessTimeoutError, ProcessCancelledError):
            raise

        except ProcessExecutionError as exc:
            raise MediaValidationError(f"Composition verification process failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise MediaValidationError(
                f"Composition verification process reported an error: {result.stderr[-4000:]}"
            )

        self._check_cancelled(cancel_event)

        return result.stdout

    @staticmethod
    def _container(path: Path) -> str:

        suffix = path.suffix.lower()

        if suffix == ".mkv":
            return "matroska"

        if suffix == ".mp4":
            return "mov"

        raise MediaValidationError(f"Unsupported composition media extension: {suffix}")

    @staticmethod
    def _integer(value: object) -> int:

        if type(value) is int:
            return value

        if isinstance(value, str) and re.fullmatch(r"-?[0-9]+", value):
            try:
                return int(value)
            except ValueError as exc:
                raise MediaValidationError("Invalid integer media metadata.") from exc

        raise MediaValidationError(f"Expected integer media metadata: {value!r}")

    @staticmethod
    def _fraction(value: object) -> Fraction:

        if not isinstance(value, str) or not re.fullmatch(r"[0-9]+/[0-9]+", value):
            raise MediaValidationError(f"Expected rational media metadata: {value!r}")

        try:
            result = Fraction(value)

        except (ValueError, ZeroDivisionError) as exc:
            raise MediaValidationError("Invalid rational media metadata.") from exc

        if result <= 0:
            raise MediaValidationError("Rational media metadata must be positive.")

        return result

    @staticmethod
    def _align_timestamp(timestamp: int) -> int:
        """Round to the nearest frame tick without floating-point math."""

        magnitude = abs(timestamp)

        aligned = ((magnitude + FRAME_TICKS // 2) // FRAME_TICKS) * FRAME_TICKS

        return -aligned if timestamp < 0 else aligned

    @staticmethod
    def _reject_constant(value: str) -> None:
        raise ValueError(f"Non-standard JSON constant: {value}")

    @staticmethod
    def _unique_object(
        pairs: list[tuple[str, Any]],
    ) -> dict[str, Any]:

        result: dict[str, Any] = {}

        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")

            result[key] = value

        return result

    @staticmethod
    def _require(
        condition: bool,
        message: str,
    ) -> None:

        if not condition:
            raise MediaValidationError(message)

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Video composition verification cancelled.")

    def validate_track(
        self,
        path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate an exact video track in an MP4 container.

        The container may also contain an audio track.
        Container stream-count validation belongs to the caller.
        """

        self._check_cancelled(cancel_event)

        self._require(
            type(expected_frames) is int and expected_frames > 0,
            "Expected frame count must be a positive integer.",
        )

        self._require(
            path.is_absolute()
            and not path.drive.startswith("\\\\")
            and path.suffix.lower() == ".mp4"
            and path.is_file(),
            "Video track must be an existing local MP4.",
        )

        stream, packets = self._inspect_video(
            path,
            cancel_event,
        )

        self._validate_profile(
            stream,
            profile,
            expected_frames,
        )

        self._validate_exact_timeline(
            stream,
            packets,
            expected_frames,
            cancel_event,
        )

        self._require(
            self._integer(stream.get("duration_ts")) == expected_frames * 1000,
            "Video presentation duration mismatch.",
        )

        self._check_cancelled(cancel_event)
