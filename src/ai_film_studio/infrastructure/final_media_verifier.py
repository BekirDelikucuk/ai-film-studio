"""Strict verification of final audiovisual MP4 composition."""

import json
import re
from fractions import Fraction
from pathlib import Path
from threading import Event
from typing import Any, Protocol

from ai_film_studio.application.ports import (
    MediaDecodeValidator,
    MediaProbe,
)
from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.media import (
    MediaMetadata,
    StreamMetadata,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.process_runner import ProcessRunner

VIDEO_TIMESCALE = 24000
VIDEO_FRAME_TICKS = 1000

AUDIO_TIMESCALE = 48000
SAMPLES_PER_FRAME = 2000

PCM_FRAME_BYTES = 4
MAX_PCM_BYTES = (2**32 - 1) - 4096

HASH_PATTERN = re.compile(r"SHA256:[0-9a-fA-F]{64}")


class VideoTrackValidator(Protocol):
    """Validate an exact composed MP4 video track."""

    def validate_track(
        self,
        path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None: ...


class AudioTrackValidator(Protocol):
    """Validate an exact composed MP4 audio track."""

    def validate_track(
        self,
        path: Path,
        *,
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None: ...


class FFmpegFinalMediaVerifier:
    """Verify final media against its composed source tracks."""

    def __init__(
        self,
        ffprobe: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        decoder: MediaDecodeValidator,
        video_validator: VideoTrackValidator,
        audio_validator: AudioTrackValidator,
        *,
        probe_timeout: float = 120.0,
    ) -> None:

        self._ffprobe = ffprobe
        self._runner = runner
        self._probe = probe
        self._decoder = decoder

        self._video_validator = video_validator
        self._audio_validator = audio_validator

        self._probe_timeout = probe_timeout

    def validate_sources(
        self,
        video_path: Path,
        audio_path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate the exact source presentation timelines."""

        self._check_cancelled(cancel_event)

        samples = self._sample_budget(expected_frames)

        video_path = self._validate_path(video_path)

        audio_path = self._validate_path(audio_path)

        video_metadata = self._probe.inspect(
            video_path,
            count_frames=True,
            cancel_event=cancel_event,
        )

        audio_metadata = self._probe.inspect(
            audio_path,
            cancel_event=cancel_event,
        )

        self._require_container(
            video_metadata,
            video_count=1,
            audio_count=0,
        )

        self._require_container(
            audio_metadata,
            video_count=0,
            audio_count=1,
        )

        video = video_metadata.video_streams[0]
        audio = audio_metadata.audio_streams[0]

        self._validate_video_metadata(
            video,
            expected_frames,
            profile,
        )

        self._validate_audio_metadata(
            audio,
            samples,
            profile,
        )

        self._validate_duration_agreement(
            video,
            audio,
            expected_frames,
        )

        self._video_validator.validate_track(
            video_path,
            expected_frames=expected_frames,
            profile=profile,
            cancel_event=cancel_event,
        )

        self._audio_validator.validate_track(
            audio_path,
            expected_samples=samples,
            profile=profile,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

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
        """Validate final media after successful source preflight."""

        self._check_cancelled(cancel_event)

        samples = self._sample_budget(expected_frames)

        video_path = self._validate_path(video_path)

        audio_path = self._validate_path(audio_path)

        final_path = self._validate_path(final_path)

        metadata = self._probe.inspect(
            final_path,
            count_frames=True,
            cancel_event=cancel_event,
        )

        self._require_container(
            metadata,
            video_count=1,
            audio_count=1,
        )

        video = metadata.video_streams[0]
        audio = metadata.audio_streams[0]

        self._validate_video_metadata(
            video,
            expected_frames,
            profile,
        )

        self._validate_audio_metadata(
            audio,
            samples,
            profile,
        )

        self._validate_duration_agreement(
            video,
            audio,
            expected_frames,
        )

        self._video_validator.validate_track(
            final_path,
            expected_frames=expected_frames,
            profile=profile,
            cancel_event=cancel_event,
        )

        self._audio_validator.validate_track(
            final_path,
            expected_samples=samples,
            profile=profile,
            cancel_event=cancel_event,
        )

        self._verify_stream_copy(
            video_path,
            final_path,
            "v:0",
            expected_frames,
            cancel_event,
        )

        expected_audio_packets = 1 + (samples + 1023) // 1024

        self._verify_stream_copy(
            audio_path,
            final_path,
            "a:0",
            expected_audio_packets,
            cancel_event,
        )

        self._decoder.validate(
            final_path,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

    @staticmethod
    def _sample_budget(
        expected_frames: int,
    ) -> int:

        if type(expected_frames) is not int or expected_frames <= 0:
            raise MediaValidationError("Expected frame count must be a positive integer.")

        samples = expected_frames * SAMPLES_PER_FRAME

        if samples * PCM_FRAME_BYTES > MAX_PCM_BYTES:
            raise MediaValidationError("Final PCM exceeds the supported WAV size.")

        return samples

    def _require_container(
        self,
        metadata: MediaMetadata,
        *,
        video_count: int,
        audio_count: int,
    ) -> None:

        self._require(
            "mp4" in metadata.format_names,
            "Expected an MP4 container.",
        )

        self._require(
            metadata.stream_count == video_count + audio_count,
            "Unexpected container stream count.",
        )

        self._require(
            len(metadata.video_streams) == video_count
            and len(metadata.audio_streams) == audio_count,
            "Unexpected video or audio stream count.",
        )

    def _validate_video_metadata(
        self,
        video: StreamMetadata,
        expected_frames: int,
        profile: OutputProfile,
    ) -> None:

        self._require(
            video.codec_type == "video"
            and video.codec_name == profile.video_codec
            and video.width == profile.width
            and video.height == profile.height
            and video.pixel_format == profile.pixel_format
            and video.average_frame_rate == profile.fps,
            "Final video profile mismatch.",
        )

        self._require(
            video.counted_frame_count == expected_frames,
            "Final decoded video frame count mismatch.",
        )

        self._require(
            video.time_base == Fraction(1, VIDEO_TIMESCALE),
            "Final video time base mismatch.",
        )

        self._require(
            video.start_time == 0,
            "Final video presentation must start at zero.",
        )

        self._require(
            video.duration_ts == expected_frames * VIDEO_FRAME_TICKS,
            "Final video duration mismatch.",
        )

    def _validate_audio_metadata(
        self,
        audio: StreamMetadata,
        expected_samples: int,
        profile: OutputProfile,
    ) -> None:

        self._require(
            audio.codec_type == "audio"
            and audio.codec_name == profile.audio_codec
            and audio.sample_rate == profile.audio_sample_rate
            and audio.channels == profile.audio_channels
            and audio.channel_layout == "stereo",
            "Final audio profile mismatch.",
        )

        self._require(
            audio.time_base == Fraction(1, AUDIO_TIMESCALE),
            "Final audio time base mismatch.",
        )

        self._require(
            audio.start_time == 0,
            "Final audio presentation must start at zero.",
        )

        self._require(
            audio.duration_ts == expected_samples,
            "Final audio duration mismatch.",
        )

    def _validate_duration_agreement(
        self,
        video: StreamMetadata,
        audio: StreamMetadata,
        expected_frames: int,
    ) -> None:

        if (
            video.duration_ts is None
            or video.time_base is None
            or audio.duration_ts is None
            or audio.time_base is None
        ):
            raise MediaValidationError("Exact track duration metadata is missing.")

        expected = Fraction(
            expected_frames,
            24,
        )

        video_duration = video.duration_ts * video.time_base

        audio_duration = audio.duration_ts * audio.time_base

        self._require(
            video_duration == audio_duration == expected,
            "Final audiovisual duration disagreement.",
        )

    def _verify_stream_copy(
        self,
        source: Path,
        final: Path,
        selector: str,
        expected_packets: int,
        cancel_event: Event | None,
    ) -> None:

        source_stream, source_packets = self._inspect_packets(
            source,
            selector,
            cancel_event,
        )

        final_stream, final_packets = self._inspect_packets(
            final,
            selector,
            cancel_event,
        )

        self._require(
            source_stream.get("codec_name") == final_stream.get("codec_name"),
            "Stream-copy codec mismatch.",
        )

        self._require(
            source_stream.get("time_base") == final_stream.get("time_base"),
            "Stream-copy time base mismatch.",
        )

        source_extradata = self._hash(source_stream.get("extradata_hash"))

        final_extradata = self._hash(final_stream.get("extradata_hash"))

        self._require(
            source_extradata == final_extradata,
            "Codec extradata SHA-256 mismatch.",
        )

        self._require(
            len(source_packets) == len(final_packets) == expected_packets,
            "Stream-copy packet count mismatch.",
        )

        source_index = self._integer(source_stream.get("index"))

        final_index = self._integer(final_stream.get("index"))

        for original, candidate in zip(
            source_packets,
            final_packets,
            strict=True,
        ):
            self._check_cancelled(cancel_event)

            self._require(
                self._integer(original.get("stream_index")) == source_index
                and self._integer(candidate.get("stream_index")) == final_index,
                "Unexpected packet stream index.",
            )

            self._require(
                self._hash(original.get("data_hash")) == self._hash(candidate.get("data_hash")),
                "Stream-copy packet SHA-256 mismatch.",
            )

            for key in (
                "pts",
                "dts",
                "duration",
                "size",
            ):
                self._require(
                    self._integer(original.get(key)) == self._integer(candidate.get(key)),
                    f"Stream-copy packet {key} mismatch.",
                )

        self._check_cancelled(cancel_event)

    def _inspect_packets(
        self,
        path: Path,
        selector: str,
        cancel_event: Event | None,
    ) -> tuple[
        dict[str, Any],
        list[dict[str, Any]],
    ]:

        self._require(
            selector in ("v:0", "a:0"),
            "Unsupported stream selector.",
        )

        arguments = [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-select_streams",
            selector,
            "-show_streams",
            "-show_packets",
            "-show_data_hash",
            "sha256",
            "-of",
            "json",
            "-i",
            str(path),
        ]

        raw = self._execute(
            arguments,
            cancel_event,
        )

        try:
            payload = json.loads(
                raw,
                parse_constant=self._reject_constant,
                object_pairs_hook=self._unique_object,
            )

        except (ValueError, RecursionError) as exc:
            raise MediaValidationError("Invalid FFprobe packet JSON.") from exc

        if not isinstance(payload, dict):
            raise MediaValidationError("Invalid packet JSON root.")

        streams = payload.get("streams")
        packets = payload.get("packets")

        if not isinstance(streams, list) or len(streams) != 1 or not isinstance(streams[0], dict):
            raise MediaValidationError("Expected exactly one selected stream.")

        if (
            not isinstance(packets, list)
            or not packets
            or not all(isinstance(packet, dict) for packet in packets)
        ):
            raise MediaValidationError("Invalid or missing packet records.")

        return streams[0], packets

    def _execute(
        self,
        arguments: list[str],
        cancel_event: Event | None,
    ) -> str:

        self._check_cancelled(cancel_event)

        try:
            result = self._runner.run(
                self._ffprobe,
                arguments,
                timeout=self._probe_timeout,
                cancel_event=cancel_event,
            )

        except (
            ProcessCancelledError,
            ProcessTimeoutError,
        ):
            raise

        except ProcessExecutionError as exc:
            raise MediaValidationError(f"Final packet inspection failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise MediaValidationError("Final packet inspection reported an error.")

        self._check_cancelled(cancel_event)

        return result.stdout

    @staticmethod
    def _validate_path(
        path: Path,
    ) -> Path:

        if (
            not isinstance(path, Path)
            or not path.is_absolute()
            or path.drive.startswith("\\\\")
            or ".." in path.parts
            or path.suffix.lower() != ".mp4"
        ):
            raise MediaValidationError("Expected an absolute local MP4 path.")

        try:
            resolved = path.resolve(strict=True)

            if (
                resolved.drive.startswith("\\\\")
                or resolved.suffix.lower() != ".mp4"
                or not resolved.is_file()
            ):
                raise MediaValidationError("Invalid local MP4 file.")

        except (OSError, RuntimeError) as exc:
            raise MediaValidationError(f"Cannot resolve final media: {path}") from exc

        return resolved

    @staticmethod
    def _integer(value: object) -> int:

        if type(value) is int:
            return value

        if isinstance(value, str) and re.fullmatch(
            r"-?[0-9]+",
            value,
        ):
            try:
                return int(value)

            except ValueError as exc:
                raise MediaValidationError("Invalid integer metadata.") from exc

        raise MediaValidationError("Expected integer metadata.")

    @staticmethod
    def _hash(value: object) -> str:

        if not isinstance(value, str) or HASH_PATTERN.fullmatch(value) is None:
            raise MediaValidationError("Invalid or missing SHA-256 metadata.")

        return value.lower()

    @staticmethod
    def _reject_constant(
        value: str,
    ) -> None:

        raise ValueError(f"Invalid JSON constant: {value}")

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
            raise ProcessCancelledError("Final media verification cancelled.")
