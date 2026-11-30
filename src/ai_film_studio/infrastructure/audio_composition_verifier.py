"""Strict AAC presentation and decoded sample verification."""

import json
import re
import wave
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from struct import error as StructError
from tempfile import TemporaryDirectory
from threading import Event
from typing import Any

from ai_film_studio.application.ports import MediaProbe
from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.process_runner import ProcessRunner

SAMPLE_RATE = 48000
CHANNELS = 2
SAMPLE_WIDTH = 2
PCM_FRAME_BYTES = 4
SAMPLES_PER_FRAME = 2000
AAC_BLOCK_SAMPLES = 1024
AAC_PRIMING = 1024
CHUNK_FRAMES = 65536
MAX_PCM_BYTES = (2**32 - 1) - 4096


class FFmpegAudioCompositionVerifier:
    """Verify the exact presentation timeline of native AAC-LC."""

    def __init__(
        self,
        ffmpeg: Path,
        ffprobe: Path,
        runner: ProcessRunner,
        probe: MediaProbe,
        *,
        probe_timeout: float = 120.0,
        process_timeout: float = 120.0,
    ) -> None:
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe
        self._runner = runner
        self._probe = probe
        self._probe_timeout = probe_timeout
        self._process_timeout = process_timeout

    def verify(
        self,
        path: Path,
        *,
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate audio-only MP4 before publication."""

        self._check_cancelled(cancel_event)

        self._validate_sample_budget(expected_samples)

        source = self._validate_path(path)

        metadata = self._probe.inspect(
            source,
            cancel_event=cancel_event,
        )

        self._require(
            "mp4" in metadata.format_names
            and metadata.stream_count == 1
            and len(metadata.audio_streams) == 1
            and not metadata.video_streams,
            "Expected an audio-only MP4 container.",
        )

        audio = metadata.audio_streams[0]

        self._require(
            audio.codec_name == profile.audio_codec
            and audio.sample_rate == profile.audio_sample_rate
            and audio.channels == profile.audio_channels
            and audio.channel_layout == "stereo"
            and audio.time_base == Fraction(1, SAMPLE_RATE)
            and audio.duration_ts == expected_samples
            and audio.start_time == 0,
            "Unexpected composed AAC stream metadata.",
        )

        stream, packets = self._inspect_audio(
            source,
            cancel_event,
        )

        self._validate_timeline(
            stream,
            packets,
            expected_samples,
            profile,
            cancel_event,
        )

        self._check_cancelled(cancel_event)

        try:
            with TemporaryDirectory(
                prefix=".audio-verify-",
                dir=source.parent,
            ) as directory:
                decoded = Path(directory) / "decoded.wav"

                self._decode(
                    source,
                    decoded,
                    cancel_event,
                )

                self._validate_decoded_pcm(
                    decoded,
                    expected_samples,
                    cancel_event,
                )

        except OSError as exc:
            raise MediaValidationError(f"Audio verification filesystem failure: {exc}") from exc

        self._check_cancelled(cancel_event)

    @staticmethod
    def _validate_sample_budget(
        expected_samples: int,
    ) -> None:

        if (
            type(expected_samples) is not int
            or expected_samples <= 0
            or expected_samples % SAMPLES_PER_FRAME != 0
        ):
            raise MediaValidationError("Expected samples must represent whole video frames.")

        if expected_samples * PCM_FRAME_BYTES > MAX_PCM_BYTES:
            raise MediaValidationError("Expected PCM samples exceed the WAV size limit.")

    def _validate_timeline(
        self,
        stream: dict[str, Any],
        packets: list[dict[str, Any]],
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None,
    ) -> None:
        """Verify AAC block timing and exact presentation boundaries."""

        self._check_cancelled(cancel_event)
        self._validate_sample_budget(expected_samples)

        self._require(
            stream.get("codec_type") == "audio"
            and stream.get("codec_name") == profile.audio_codec
            and stream.get("profile") == "LC"
            and self._integer(stream.get("sample_rate")) == profile.audio_sample_rate
            and self._integer(stream.get("channels")) == profile.audio_channels
            and stream.get("channel_layout") == "stereo"
            and stream.get("time_base") == "1/48000",
            "AAC composition profile mismatch.",
        )

        self._require(
            self._integer(stream.get("start_pts")) == 0,
            "AAC presentation must start at zero.",
        )

        self._require(
            self._integer(stream.get("duration_ts")) == expected_samples,
            "AAC presentation duration mismatch.",
        )

        expected_padding = (-expected_samples) % AAC_BLOCK_SAMPLES

        expected_packet_count = 1 + (expected_samples + AAC_BLOCK_SAMPLES - 1) // AAC_BLOCK_SAMPLES

        self._require(
            len(packets) == expected_packet_count,
            "AAC packet count mismatch.",
        )

        stream_index = self._integer(stream.get("index"))

        skip_records: list[tuple[int, int]] = []
        discard_records: list[tuple[int, int]] = []

        packet_duration_sum = 0
        packet_end = 0

        for index, packet in enumerate(packets):
            self._check_cancelled(cancel_event)

            self._require(
                self._integer(packet.get("stream_index")) == stream_index,
                "Unexpected AAC packet stream index.",
            )

            pts = self._integer(packet.get("pts"))
            dts = self._integer(packet.get("dts"))
            duration = self._integer(packet.get("duration"))

            expected_pts = index * AAC_BLOCK_SAMPLES - AAC_PRIMING

            self._require(
                pts == expected_pts and dts == expected_pts,
                "AAC packet timeline mismatch.",
            )

            self._require(
                duration == AAC_BLOCK_SAMPLES,
                "AAC packet block duration mismatch.",
            )

            packet_duration_sum += duration
            packet_end = pts + duration

            side_data = packet.get("side_data_list", [])

            self._require(
                isinstance(side_data, list),
                "Invalid AAC packet side data.",
            )

            for record in side_data:
                self._check_cancelled(cancel_event)

                self._require(
                    isinstance(record, dict),
                    "Invalid AAC side data record.",
                )

                if record.get("side_data_type") != "Skip Samples":
                    self._require(
                        "skip_samples" not in record and "discard_padding" not in record,
                        "Unexpected AAC trimming metadata type.",
                    )
                    continue

                skip = self._integer(record.get("skip_samples"))

                discard = self._integer(record.get("discard_padding"))

                self._require(
                    0 <= skip <= AAC_BLOCK_SAMPLES and 0 <= discard < AAC_BLOCK_SAMPLES,
                    "Invalid AAC priming or padding value.",
                )

                self._require(
                    not (skip and discard),
                    "Unexpected combined AAC trimming record.",
                )

                if skip:
                    skip_records.append((index, skip))

                if discard:
                    discard_records.append((index, discard))

        expected_discard_records = (
            [(expected_packet_count - 1, expected_padding)] if expected_padding else []
        )

        self._require(
            skip_records == [(0, AAC_PRIMING)],
            "AAC priming value or location mismatch.",
        )

        self._require(
            discard_records == expected_discard_records,
            "AAC padding value or location mismatch.",
        )

        self._require(
            packet_end - expected_padding == expected_samples,
            "Adjusted AAC packet end mismatch.",
        )

        self._require(
            packet_duration_sum - AAC_PRIMING - expected_padding == expected_samples,
            "Adjusted AAC packet sample count mismatch.",
        )

        self._check_cancelled(cancel_event)

    def _inspect_audio(
        self,
        path: Path,
        cancel_event: Event | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:

        arguments = [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-select_streams",
            "a:0",
            "-show_streams",
            "-show_packets",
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
                raise ValueError("Invalid AAC stream or packet structure.")

            for packet in packets:
                self._check_cancelled(cancel_event)

                if not isinstance(packet, dict):
                    raise ValueError("Invalid AAC packet record.")

            stream: dict[str, Any] = streams[0]
            typed_packets: list[dict[str, Any]] = packets

            return stream, typed_packets

        except (ValueError, RecursionError) as exc:
            raise MediaValidationError(f"Invalid AAC probe JSON: {exc}") from exc

    def _decode(
        self,
        source: Path,
        destination: Path,
        cancel_event: Event | None,
    ) -> None:
        """Fully decode AAC without trimming or resampling filters."""

        arguments = [
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-err_detect",
            "explode",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-c:a",
            "pcm_s16le",
            "-vn",
            "-sn",
            "-dn",
            "-f",
            "wav",
            str(destination),
        ]

        self._execute(
            self._ffmpeg,
            arguments,
            timeout=self._process_timeout,
            cancel_event=cancel_event,
        )

    def _validate_decoded_pcm(
        self,
        path: Path,
        expected_samples: int,
        cancel_event: Event | None,
    ) -> None:

        self._check_cancelled(cancel_event)
        self._validate_sample_budget(expected_samples)

        try:
            with wave.open(str(path), "rb") as audio:
                self._require(
                    audio.getcomptype() == "NONE"
                    and audio.getframerate() == SAMPLE_RATE
                    and audio.getnchannels() == CHANNELS
                    and audio.getsampwidth() == SAMPLE_WIDTH,
                    "Unexpected decoded AAC PCM profile.",
                )

                self._require(
                    audio.getnframes() == expected_samples,
                    "Decoded AAC sample count mismatch.",
                )

                remaining = expected_samples

                while remaining:
                    self._check_cancelled(cancel_event)

                    count = min(remaining, CHUNK_FRAMES)

                    data = audio.readframes(count)

                    self._require(
                        len(data) == count * PCM_FRAME_BYTES,
                        "Truncated decoded AAC samples.",
                    )

                    remaining -= count

                self._require(
                    not audio.readframes(1),
                    "Unexpected extra decoded AAC samples.",
                )

        except (
            wave.Error,
            EOFError,
            ValueError,
            StructError,
            OSError,
        ) as exc:
            raise MediaValidationError(f"Invalid decoded AAC PCM data: {exc}") from exc

        self._check_cancelled(cancel_event)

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

        except (ProcessCancelledError, ProcessTimeoutError):
            raise

        except ProcessExecutionError as exc:
            raise MediaValidationError(f"AAC verification process failed: {exc}") from exc

        if result.returncode != 0 or result.stderr.strip():
            raise MediaValidationError(
                f"AAC verification process reported an error: {result.stderr[-4000:]}"
            )

        self._check_cancelled(cancel_event)

        return result.stdout

    @staticmethod
    def _validate_path(path: Path) -> Path:

        if not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".mp4":
            raise MediaValidationError("Expected an absolute local MP4 audio path.")

        try:
            source = path.resolve(strict=True)

            if (
                source.drive.startswith("\\\\")
                or source.suffix.lower() != ".mp4"
                or not source.is_file()
            ):
                raise MediaValidationError("Invalid composed audio path.")

        except (OSError, RuntimeError, ValueError) as exc:
            raise MediaValidationError(f"Unable to resolve composed audio: {path}") from exc

        return source

    @staticmethod
    def _integer(value: object) -> int:

        if type(value) is int:
            return value

        if isinstance(value, str) and re.fullmatch(r"-?[0-9]+", value):
            try:
                return int(value)
            except ValueError as exc:
                raise MediaValidationError("Invalid AAC integer metadata.") from exc

        raise MediaValidationError(f"Expected AAC integer metadata: {value!r}")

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
            raise ProcessCancelledError("Audio composition verification cancelled.")

    def validate_track(
        self,
        path: Path,
        *,
        expected_samples: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Validate an exact AAC track in an MP4 container.

        The container may also contain a video track.
        Container stream-count validation belongs to the caller.
        """

        self._check_cancelled(cancel_event)

        self._validate_sample_budget(expected_samples)

        source = self._validate_path(path)

        stream, packets = self._inspect_audio(
            source,
            cancel_event,
        )

        self._validate_timeline(
            stream,
            packets,
            expected_samples,
            profile,
            cancel_event,
        )

        try:
            with TemporaryDirectory(
                prefix=".audio-verify-",
                dir=source.parent,
            ) as directory:
                decoded = Path(directory) / "decoded.wav"

                self._decode(
                    source,
                    decoded,
                    cancel_event,
                )

                self._validate_decoded_pcm(
                    decoded,
                    expected_samples,
                    cancel_event,
                )

        except OSError as exc:
            raise MediaValidationError(f"Audio track verification failed: {exc}") from exc

        self._check_cancelled(cancel_event)
