"""Immutable metadata models for inspected local media."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path


@dataclass(frozen=True, slots=True)
class StreamMetadata:
    """Metadata reported for an individual media stream."""

    index: int
    codec_type: str
    codec_name: str | None = None

    width: int | None = None
    height: int | None = None
    pixel_format: str | None = None

    average_frame_rate: Fraction | None = None
    nominal_frame_rate: Fraction | None = None
    time_base: Fraction | None = None

    reported_frame_count: int | None = None
    counted_frame_count: int | None = None

    duration_seconds: Decimal | None = None
    duration_ts: int | None = None
    start_time: Decimal | None = None

    sample_rate: int | None = None
    channels: int | None = None
    channel_layout: str | None = None
    sample_format: str | None = None
    initial_padding: int | None = None

    bit_rate: int | None = None


@dataclass(frozen=True, slots=True)
class MediaMetadata:
    """Container metadata and its ordered media streams."""

    path: Path
    format_names: tuple[str, ...]
    streams: tuple[StreamMetadata, ...]

    duration_seconds: Decimal | None = None
    file_size_bytes: int | None = None
    bit_rate: int | None = None
    start_time: Decimal | None = None

    @property
    def video_streams(self) -> tuple[StreamMetadata, ...]:
        """Return video streams in their original order."""
        return tuple(stream for stream in self.streams if stream.codec_type == "video")

    @property
    def audio_streams(self) -> tuple[StreamMetadata, ...]:
        """Return audio streams in their original order."""
        return tuple(stream for stream in self.streams if stream.codec_type == "audio")

    @property
    def stream_count(self) -> int:
        """Return the number of reported streams."""
        return len(self.streams)
