"""Verify complete intermediate audiovisual shots."""

import hashlib
import json
import wave
from fractions import Fraction
from pathlib import Path
from struct import error as StructError
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any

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
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.infrastructure.process_runner import ProcessRunner

SAMPLE_RATE = 48000
SAMPLES_PER_FRAME = 2000
PCM_FRAME_BYTES = 4
READ_CHUNK_FRAMES = 65536

PTS_TOLERANCE = Fraction(1, 2000)
END_TOLERANCE = Fraction(1, 1000)
MKV_TIME_BASE = Fraction(1, 1000)


class FFmpegCompleteShotVerifier:
    """Verify stream profiles, timing and media preservation."""

    def __init__(
        self,
        ffmpeg: Path,
        ffprobe: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        decoder: MediaDecodeValidator,
        *,
        probe_timeout: float = 30.0,
        process_timeout: float = 120.0,
    ) -> None:
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe
        self._runner = runner
        self._probe = probe
        self._decoder = decoder
        self._probe_timeout = probe_timeout
        self._process_timeout = process_timeout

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
        """Raise an error unless the complete shot passes verification."""

        self._check_cancelled(cancel_event)

        expected_frames = shot.frame_count
        expected_samples = expected_frames * SAMPLES_PER_FRAME

        self._verify_metadata(
            complete_path,
            expected_frames,
            profile,
            cancel_event,
        )

        before = self._inspect_packets(
            video_path,
            cancel_event,
        )

        after = self._inspect_packets(
            complete_path,
            cancel_event,
        )

        try:
            self._verify_packets(
                before,
                after,
                expected_frames,
                expected_samples,
                profile,
                cancel_event=cancel_event,
            )

        except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
            raise MediaValidationError(f"Invalid complete shot packet metadata: {exc}") from exc

        self._check_cancelled(cancel_event)

        source_pcm = self._pcm_signature(
            audio_path,
            expected_samples,
            cancel_event,
        )

        try:
            with TemporaryDirectory(
                prefix=".complete-verify-",
                dir=complete_path.parent,
            ) as directory:
                extracted = Path(directory) / "extracted.wav"

                self._extract_audio(
                    complete_path,
                    extracted,
                    cancel_event,
                )

                extracted_pcm = self._pcm_signature(
                    extracted,
                    expected_samples,
                    cancel_event,
                )

                self._require(
                    source_pcm == extracted_pcm,
                    "Decoded PCM content differs from normalized audio.",
                )

        except OSError as exc:
            raise MediaValidationError(f"Unable to verify complete shot audio: {exc}") from exc

        self._check_cancelled(cancel_event)

        self._decoder.validate(
            complete_path,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

    def _verify_metadata(
        self,
        path: Path,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None,
    ) -> None:

        metadata = self._probe.inspect(
            path,
            count_frames=True,
            cancel_event=cancel_event,
        )

        self._require(
            "matroska" in metadata.format_names,
            "Expected Matroska container.",
        )

        self._require(
            metadata.stream_count == 2
            and len(metadata.video_streams) == 1
            and len(metadata.audio_streams) == 1,
            "Expected exactly one video and one audio stream.",
        )

        video = metadata.video_streams[0]
        audio = metadata.audio_streams[0]

        self._require(
            video.codec_name == profile.video_codec
            and video.width == profile.width
            and video.height == profile.height
            and video.pixel_format == profile.pixel_format
            and video.average_frame_rate == Fraction(profile.fps, 1)
            and video.counted_frame_count == expected_frames,
            "Unexpected complete shot video profile or frame count.",
        )

        self._require(
            audio.codec_name == "pcm_s16le"
            and audio.sample_rate == SAMPLE_RATE
            and audio.channels == 2
            and audio.channel_layout in (None, "stereo"),
            "Unexpected complete shot audio profile.",
        )

        self._require(
            video.time_base == MKV_TIME_BASE and audio.time_base == MKV_TIME_BASE,
            "Unexpected Matroska time base.",
        )

    def _inspect_packets(
        self,
        path: Path,
        cancel_event: Event | None,
    ) -> dict[str, Any]:

        arguments = [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "matroska",
            "-show_packets",
            "-show_streams",
            "-show_format",
            "-show_data_hash",
            "sha256",
            "-show_entries",
            (
                "stream=index,codec_type,sample_aspect_ratio,"
                "color_range,extradata_hash:"
                "packet=stream_index,pts_time,size,data_hash:"
                "format=duration"
            ),
            "-of",
            "json",
            "-i",
            str(path),
        ]

        result = self._execute(
            self._ffprobe,
            arguments,
            self._probe_timeout,
            cancel_event,
        )

        try:
            payload = json.loads(
                result,
                parse_constant=self._reject_json_constant,
                object_pairs_hook=self._unique_json_object,
            )

        except (ValueError, RecursionError) as exc:
            raise MediaValidationError("Invalid FFprobe packet JSON.") from exc

        if not isinstance(payload, dict):
            raise MediaValidationError("Expected FFprobe JSON object.")

        self._validate_packet_structure(payload)

        return payload

    @staticmethod
    def _reject_json_constant(value: str) -> None:
        raise ValueError(f"Unsupported JSON numeric constant: {value}")

    @staticmethod
    def _unique_json_object(
        pairs: list[tuple[str, Any]],
    ) -> dict[str, Any]:

        result: dict[str, Any] = {}

        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")

            result[key] = value

        return result

    @staticmethod
    def _validate_packet_structure(
        payload: dict[str, Any],
    ) -> None:

        streams = payload.get("streams")
        packets = payload.get("packets")
        format_data = payload.get("format")

        if (
            not isinstance(streams, list)
            or not streams
            or not isinstance(packets, list)
            or not packets
            or not isinstance(format_data, dict)
        ):
            raise MediaValidationError("Invalid FFprobe packet structure.")

        indices: set[int] = set()
        audio_indices: set[int] = set()

        for stream in streams:
            if not isinstance(stream, dict):
                raise MediaValidationError("Invalid FFprobe stream object.")

            index = stream.get("index")
            codec_type = stream.get("codec_type")

            if (
                type(index) is not int
                or index < 0
                or index in indices
                or not isinstance(codec_type, str)
                or not codec_type
            ):
                raise MediaValidationError("Invalid or duplicate FFprobe stream index.")

            indices.add(index)

            if codec_type == "audio":
                audio_indices.add(index)

        for packet in packets:
            if not isinstance(packet, dict):
                raise MediaValidationError("Invalid FFprobe packet object.")

            index = packet.get("stream_index")

            if type(index) is not int or index not in indices:
                raise MediaValidationError("Invalid FFprobe packet stream index.")

            if not isinstance(packet.get("pts_time"), str):
                raise MediaValidationError("Invalid FFprobe packet timestamp.")

            if index in audio_indices:
                size = packet.get("size")

                if not (
                    (type(size) is int and size > 0)
                    or (isinstance(size, str) and size.isascii() and size.isdecimal())
                ):
                    raise MediaValidationError("Invalid FFprobe PCM packet size type.")

        if not isinstance(format_data.get("duration"), str):
            raise MediaValidationError("Invalid FFprobe container duration.")

    def _verify_packets(
        self,
        before: dict[str, Any],
        after: dict[str, Any],
        expected_frames: int,
        expected_samples: int,
        profile: OutputProfile,
        *,
        cancel_event: Event | None = None,
    ) -> None:

        self._check_cancelled(cancel_event)

        source_video = self._stream(before, "video")
        target_video = self._stream(after, "video")
        target_audio = self._stream(after, "audio")

        self._require(
            len(before["streams"]) == 1 and len(after["streams"]) == 2,
            "Unexpected intermediate stream count.",
        )

        self._require(
            target_video["sample_aspect_ratio"] == "1:1" and target_video["color_range"] == "tv",
            "Unexpected video aspect ratio or color range.",
        )

        source_packets = self._packets(
            before,
            source_video["index"],
        )

        target_packets = self._packets(
            after,
            target_video["index"],
        )

        self._require(
            len(source_packets) == expected_frames and len(target_packets) == expected_frames,
            "Unexpected video packet count.",
        )

        source_hashes = [self._validated_hash(packet["data_hash"]) for packet in source_packets]

        target_hashes = [self._validated_hash(packet["data_hash"]) for packet in target_packets]

        self._require(
            source_hashes == target_hashes,
            "Video packet SHA-256 mismatch.",
        )

        self._require(
            self._validated_hash(source_video["extradata_hash"])
            == self._validated_hash(target_video["extradata_hash"]),
            "H.264 extradata SHA-256 mismatch.",
        )

        source_pts = [Fraction(packet["pts_time"]) for packet in source_packets]

        target_pts = [Fraction(packet["pts_time"]) for packet in target_packets]

        self._require(
            source_pts == target_pts,
            "Video presentation timestamps changed during muxing.",
        )

        self._verify_timeline(
            after,
            target_audio,
            target_pts,
            expected_frames,
            expected_samples,
            profile,
            cancel_event,
        )

    def _verify_timeline(
        self,
        after: dict[str, Any],
        target_audio: dict[str, Any],
        target_pts: list[Fraction],
        expected_frames: int,
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None,
    ) -> None:
        """Verify shared audiovisual presentation timelines."""
        ordered_pts = sorted(target_pts)

        self._require(
            bool(ordered_pts) and ordered_pts[0] == 0,
            "Video must start at zero presentation timestamp.",
        )

        for index, timestamp in enumerate(ordered_pts):
            self._check_cancelled(cancel_event)
            expected = Fraction(index, profile.fps)

            self._require(
                abs(timestamp - expected) <= PTS_TOLERANCE,
                f"Video PTS outside tolerance at frame {index}.",
            )

        audio_packets = self._packets(
            after,
            target_audio["index"],
        )

        self._require(
            bool(audio_packets),
            "Missing PCM audio packets.",
        )

        self._require(
            Fraction(audio_packets[0]["pts_time"]) == 0,
            "Audio must start at zero presentation timestamp.",
        )

        accumulated_samples = 0

        for packet in audio_packets:
            self._check_cancelled(cancel_event)
            timestamp = Fraction(packet["pts_time"])

            expected = Fraction(
                accumulated_samples,
                SAMPLE_RATE,
            )

            self._require(
                abs(timestamp - expected) <= PTS_TOLERANCE,
                "Audio PTS outside tolerance.",
            )

            size = int(packet["size"])

            self._require(
                size > 0 and size % PCM_FRAME_BYTES == 0,
                "Invalid PCM audio packet size.",
            )

            accumulated_samples += size // PCM_FRAME_BYTES

        self._require(
            accumulated_samples == expected_samples,
            "Unexpected PCM packet sample count.",
        )

        video_end = ordered_pts[-1] + Fraction(1, profile.fps)

        last_audio = audio_packets[-1]

        audio_end = Fraction(last_audio["pts_time"]) + Fraction(
            int(last_audio["size"]) // PCM_FRAME_BYTES,
            SAMPLE_RATE,
        )

        self._require(
            abs(video_end - audio_end) <= END_TOLERANCE,
            "Audio and video track end difference outside tolerance.",
        )

        self._check_cancelled(cancel_event)

        duration = Fraction(after["format"]["duration"])

        self._require(
            abs(duration - Fraction(expected_frames, profile.fps)) <= END_TOLERANCE,
            "Container duration outside tolerance.",
        )

    def validate_cached(
        self,
        path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify a standalone complete shot without source intermediates.

        The caller must authorize paths and verify cache content identity.
        """

        self._check_cancelled(cancel_event)

        if type(expected_frames) is not int or expected_frames <= 0:
            raise MediaValidationError("Expected a positive integer frame count.")

        if expected_frames * SAMPLES_PER_FRAME * PCM_FRAME_BYTES > ((2**32 - 1) - 4096):
            raise MediaValidationError("Expected PCM data exceeds supported WAV size.")

        if not isinstance(profile, OutputProfile):
            raise MediaValidationError("Expected an OutputProfile model.")

        if (
            not isinstance(path, Path)
            or not path.is_absolute()
            or path.drive.startswith("\\\\")
            or path.suffix.lower() != ".mkv"
        ):
            raise MediaValidationError("Expected an absolute local MKV path.")

        try:
            if not path.is_file():
                raise MediaValidationError("Cached media file is missing.")

        except OSError as exc:
            raise MediaValidationError("Cannot inspect cached media.") from exc

        expected_samples = expected_frames * SAMPLES_PER_FRAME

        self._verify_metadata(
            path,
            expected_frames,
            profile,
            cancel_event,
        )

        payload = self._inspect_packets(
            path,
            cancel_event,
        )

        try:
            self._verify_cached_packets(
                payload,
                expected_frames,
                expected_samples,
                profile,
                cancel_event,
            )

        except (
            KeyError,
            TypeError,
            ValueError,
            ZeroDivisionError,
        ) as exc:
            raise MediaValidationError(f"Invalid cached shot packet metadata: {exc}") from exc

        self._check_cancelled(cancel_event)

        try:
            with TemporaryDirectory(
                prefix=".cached-verify-",
                dir=path.parent,
            ) as directory:
                extracted = Path(directory) / "extracted.wav"

                self._extract_audio(
                    path,
                    extracted,
                    cancel_event,
                )

                self._pcm_signature(
                    extracted,
                    expected_samples,
                    cancel_event,
                )

        except OSError as exc:
            raise MediaValidationError(f"Unable to verify cached PCM audio: {exc}") from exc

        self._check_cancelled(cancel_event)

        self._decoder.validate(
            path,
            cancel_event=cancel_event,
        )

        self._check_cancelled(cancel_event)

    def _verify_cached_packets(
        self,
        payload: dict[str, Any],
        expected_frames: int,
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None,
    ) -> None:
        """Verify standalone packet counts and media timelines."""

        self._check_cancelled(cancel_event)

        video = self._stream(payload, "video")
        audio = self._stream(payload, "audio")

        self._require(
            len(payload["streams"]) == 2,
            "Unexpected cached stream count.",
        )

        self._require(
            video["sample_aspect_ratio"] == "1:1" and video["color_range"] == "tv",
            "Unexpected video aspect ratio or color range.",
        )

        video_packets = self._packets(
            payload,
            video["index"],
        )

        self._require(
            len(video_packets) == expected_frames,
            "Unexpected video packet count.",
        )

        self._validated_hash(video["extradata_hash"])

        target_pts: list[Fraction] = []

        for packet in video_packets:
            self._check_cancelled(cancel_event)

            self._validated_hash(packet["data_hash"])

            target_pts.append(Fraction(packet["pts_time"]))

        self._verify_timeline(
            payload,
            audio,
            target_pts,
            expected_frames,
            expected_samples,
            profile,
            cancel_event,
        )

    @staticmethod
    def _stream(
        metadata: dict[str, Any],
        codec_type: str,
    ) -> dict[str, Any]:

        streams = [stream for stream in metadata["streams"] if stream["codec_type"] == codec_type]

        if len(streams) != 1 or not isinstance(streams[0], dict):
            raise MediaValidationError(f"Expected exactly one {codec_type} stream.")

        return streams[0]

    @staticmethod
    def _packets(
        metadata: dict[str, Any],
        stream_index: int,
    ) -> list[dict[str, Any]]:

        return [packet for packet in metadata["packets"] if packet["stream_index"] == stream_index]

    @staticmethod
    def _validated_hash(value: object) -> str:

        if not isinstance(value, str):
            raise MediaValidationError("Invalid SHA-256 value.")

        algorithm, separator, digest = value.partition(":")

        if (
            algorithm.lower() != "sha256"
            or separator != ":"
            or len(digest) != 64
            or any(char not in "0123456789abcdefABCDEF" for char in digest)
        ):
            raise MediaValidationError("Invalid SHA-256 format.")

        return digest.lower()

    def _extract_audio(
        self,
        source: Path,
        output: Path,
        cancel_event: Event | None,
    ) -> None:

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
            "pcm_s16le",
            "-f",
            "wav",
            str(output),
        ]

        self._execute(
            self._ffmpeg,
            arguments,
            self._process_timeout,
            cancel_event,
        )

    def _pcm_signature(
        self,
        path: Path,
        expected_samples: int,
        cancel_event: Event | None,
    ) -> tuple[int, str]:

        digest = hashlib.sha256()

        try:
            with wave.open(str(path), "rb") as audio:
                samples = audio.getnframes()

                self._require(
                    audio.getcomptype() == "NONE"
                    and audio.getnchannels() == 2
                    and audio.getsampwidth() == 2
                    and audio.getframerate() == SAMPLE_RATE,
                    "Unexpected decoded PCM format.",
                )

                self._require(
                    samples == expected_samples,
                    "Unexpected decoded PCM sample count.",
                )

                remaining = samples

                while remaining:
                    self._check_cancelled(cancel_event)

                    count = min(
                        remaining,
                        READ_CHUNK_FRAMES,
                    )

                    data = audio.readframes(count)

                    self._require(
                        len(data) == count * PCM_FRAME_BYTES,
                        "Truncated decoded PCM data.",
                    )

                    digest.update(data)

                    remaining -= count

        except (
            OSError,
            wave.Error,
            EOFError,
            ValueError,
            StructError,
        ) as exc:
            raise MediaValidationError(f"Unable to read verified PCM audio: {exc}") from exc

        return samples, digest.hexdigest()

    def _execute(
        self,
        executable: Path,
        arguments: list[str],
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
            raise MediaValidationError(f"Complete shot verification process failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise MediaValidationError("Complete shot verification process reported an error.")

        return result.stdout

    @staticmethod
    def _require(condition: bool, message: str) -> None:

        if not condition:
            raise MediaValidationError(message)

    @staticmethod
    def _check_cancelled(cancel_event: Event | None) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Complete shot verification cancelled.")
