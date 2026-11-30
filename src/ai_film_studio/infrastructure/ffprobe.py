"""Local FFprobe metadata inspection and JSON parsing."""

import json
import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from threading import Event
from typing import cast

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
from ai_film_studio.infrastructure.process_runner import (
    ProcessRunner,
)

DEFAULT_PROBE_TIMEOUT = 30.0

_SUPPORTED_EXTENSIONS = frozenset(
    {
        ".mp4",
        ".mkv",
        ".wav",
    }
)


def _object(
    value: object,
    field: str,
) -> dict[str, object]:
    """Require a JSON object."""
    if not isinstance(value, dict):
        raise MediaValidationError(f"Invalid metadata object: {field}")

    return cast(dict[str, object], value)


def _text(
    value: object,
    field: str,
) -> str | None:
    """Parse an optional metadata string."""
    if value is None or value == "N/A":
        return None

    if isinstance(value, str) and value.strip():
        return value

    raise MediaValidationError(f"Invalid metadata string: {field}")


def _integer(
    value: object,
    field: str,
    *,
    minimum: int = 0,
) -> int | None:
    """Parse an optional integer without rounding."""
    if value is None or value == "N/A":
        return None

    if isinstance(value, bool):
        raise MediaValidationError(f"Invalid metadata integer: {field}")

    if isinstance(value, int):
        result = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            result = int(value)
        except ValueError as exc:
            raise MediaValidationError(f"Invalid metadata integer: {field}") from exc
    else:
        raise MediaValidationError(f"Invalid metadata integer: {field}")

    if result < minimum:
        raise MediaValidationError(f"Metadata integer out of range: {field}")

    return result


def _decimal(
    value: object,
    field: str,
    *,
    allow_negative: bool = False,
) -> Decimal | None:
    """Parse a finite metadata decimal."""
    if value is None or value == "N/A":
        return None

    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise MediaValidationError(f"Invalid metadata decimal: {field}")

    try:
        result = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise MediaValidationError(f"Invalid metadata decimal: {field}") from exc

    if not result.is_finite():
        raise MediaValidationError(f"Non-finite metadata decimal: {field}")

    if not allow_negative and result < 0:
        raise MediaValidationError(f"Negative metadata decimal: {field}")

    return result


def _fraction(
    value: object,
    field: str,
    *,
    allow_unknown_rate: bool = False,
) -> Fraction | None:
    """Parse a positive FFprobe rational value."""
    if value is None or value == "N/A":
        return None

    if allow_unknown_rate and value == "0/0":
        return None

    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+/[0-9]+", value):
        raise MediaValidationError(f"Invalid metadata rational: {field}")

    try:
        result = Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise MediaValidationError(f"Invalid metadata rational: {field}") from exc

    if allow_unknown_rate and result == 0:
        return None

    if result <= 0:
        raise MediaValidationError(f"Non-positive metadata rational: {field}")

    return result


def _parse_stream(
    raw: dict[str, object],
) -> StreamMetadata:
    """Convert a stream object into immutable metadata."""
    index = _integer(raw.get("index"), "stream.index")
    codec_type = _text(
        raw.get("codec_type"),
        "stream.codec_type",
    )

    if index is None or codec_type is None:
        raise MediaValidationError("Stream index and codec type are required.")

    return StreamMetadata(
        index=index,
        codec_type=codec_type,
        codec_name=_text(raw.get("codec_name"), "codec_name"),
        width=_integer(raw.get("width"), "width", minimum=1),
        height=_integer(raw.get("height"), "height", minimum=1),
        pixel_format=_text(raw.get("pix_fmt"), "pix_fmt"),
        average_frame_rate=_fraction(
            raw.get("avg_frame_rate"),
            "avg_frame_rate",
            allow_unknown_rate=True,
        ),
        nominal_frame_rate=_fraction(
            raw.get("r_frame_rate"),
            "r_frame_rate",
            allow_unknown_rate=True,
        ),
        time_base=_fraction(raw.get("time_base"), "time_base"),
        reported_frame_count=_integer(raw.get("nb_frames"), "nb_frames"),
        counted_frame_count=_integer(raw.get("nb_read_frames"), "nb_read_frames"),
        duration_seconds=_decimal(raw.get("duration"), "stream.duration"),
        duration_ts=_integer(raw.get("duration_ts"), "duration_ts"),
        start_time=_decimal(
            raw.get("start_time"),
            "stream.start_time",
            allow_negative=True,
        ),
        sample_rate=_integer(
            raw.get("sample_rate"),
            "sample_rate",
            minimum=1,
        ),
        channels=_integer(raw.get("channels"), "channels", minimum=1),
        channel_layout=_text(
            raw.get("channel_layout"),
            "channel_layout",
        ),
        sample_format=_text(raw.get("sample_fmt"), "sample_fmt"),
        initial_padding=_integer(
            raw.get("initial_padding"),
            "initial_padding",
        ),
        bit_rate=_integer(raw.get("bit_rate"), "stream.bit_rate"),
    )


def _reject_json_constant(value: str) -> object:
    """Reject non-standard JSON numeric constants."""
    raise MediaValidationError(f"Invalid JSON numeric constant: {value}")


def _unique_json_object(
    pairs: list[tuple[str, object]],
) -> dict[str, object]:
    """Reject duplicate JSON object keys."""
    result: dict[str, object] = {}

    for key, value in pairs:
        if key in result:
            raise MediaValidationError(f"Duplicate JSON metadata key: {key}")

        result[key] = value

    return result


def parse_metadata(
    payload: str,
    path: Path,
) -> MediaMetadata:
    """Parse FFprobe JSON into typed metadata."""
    try:
        decoded: object = json.loads(
            payload,
            parse_float=Decimal,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_object,
        )
    except (ValueError, RecursionError) as exc:
        raise MediaValidationError("Invalid FFprobe JSON output.") from exc

    root = _object(decoded, "root")
    container = _object(root.get("format"), "format")

    raw_streams = root.get("streams")

    if not isinstance(raw_streams, list) or not raw_streams:
        raise MediaValidationError("FFprobe returned no media streams.")

    streams = tuple(
        _parse_stream(_object(raw, "stream")) for raw in cast(list[object], raw_streams)
    )

    indices = {stream.index for stream in streams}

    if len(indices) != len(streams):
        raise MediaValidationError("Duplicate media stream indices.")

    reported_streams = _integer(container.get("nb_streams"), "nb_streams")

    if reported_streams is not None and reported_streams != len(streams):
        raise MediaValidationError("Media stream count mismatch.")

    format_name = _text(container.get("format_name"), "format_name")

    if format_name is None:
        raise MediaValidationError("Missing media format name.")

    format_names = tuple(name.strip() for name in format_name.split(","))

    if not all(format_names):
        raise MediaValidationError("Invalid media format names.")

    return MediaMetadata(
        path=path,
        format_names=format_names,
        streams=streams,
        duration_seconds=_decimal(container.get("duration"), "format.duration"),
        file_size_bytes=_integer(container.get("size"), "format.size"),
        bit_rate=_integer(container.get("bit_rate"), "format.bit_rate"),
        start_time=_decimal(
            container.get("start_time"),
            "format.start_time",
            allow_negative=True,
        ),
    )


class FFprobeAdapter:
    """Inspect existing local media through ProcessRunner."""

    def __init__(
        self,
        executable: Path,
        runner: ProcessRunner,
        *,
        timeout: float = DEFAULT_PROBE_TIMEOUT,
    ) -> None:
        self._executable = executable
        self._runner = runner
        self._timeout = timeout

    def inspect(
        self,
        path: Path,
        *,
        count_frames: bool = False,
        cancel_event: Event | None = None,
    ) -> MediaMetadata:
        """Inspect container and stream metadata."""
        resolved = self._validate_path(path)

        arguments = [
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,wav",
            "-show_format",
            "-show_streams",
        ]

        if count_frames:
            arguments.append("-count_frames")

        arguments.extend(
            [
                "-of",
                "json",
                "-i",
                str(resolved),
            ]
        )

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
            raise MediaValidationError(f"FFprobe inspection failed: {resolved}: {exc}") from exc

        if result.stderr.strip():
            raise MediaValidationError(f"FFprobe reported media errors: {result.stderr[-4000:]}")

        return parse_metadata(result.stdout, resolved)

    def _validate_path(self, path: Path) -> Path:
        """Require an existing absolute local media file."""
        if not path.is_absolute():
            raise MediaValidationError("Media path must be absolute.")

        if path.drive.startswith("\\\\"):
            raise MediaValidationError("Network and device media paths are unsupported.")

        try:
            resolved = path.resolve(strict=True)

            if resolved.drive.startswith("\\\\"):
                raise MediaValidationError("Resolved network media path is unsupported.")

            if not resolved.is_file():
                raise MediaValidationError(f"Media path is not a file: {resolved}")

        except (OSError, RuntimeError, ValueError) as exc:
            raise MediaValidationError(f"Invalid media path: {path}") from exc

        if resolved.suffix.lower() not in _SUPPORTED_EXTENSIONS:
            raise MediaValidationError(f"Unsupported media extension: {resolved}")

        return resolved
