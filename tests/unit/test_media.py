"""Tests for immutable media metadata models."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from ai_film_studio.domain.media import (
    MediaMetadata,
    StreamMetadata,
)


def test_stream_filtering() -> None:
    streams = (
        StreamMetadata(index=0, codec_type="video"),
        StreamMetadata(index=1, codec_type="audio"),
        StreamMetadata(index=2, codec_type="subtitle"),
        StreamMetadata(index=3, codec_type="video"),
    )

    metadata = MediaMetadata(
        path=Path("video.mp4"),
        format_names=("mov", "mp4"),
        streams=streams,
    )

    assert metadata.stream_count == 4
    assert metadata.video_streams == (
        streams[0],
        streams[3],
    )
    assert metadata.audio_streams == (streams[1],)
    assert metadata.streams == streams


def test_optional_metadata_defaults() -> None:
    stream = StreamMetadata(
        index=0,
        codec_type="video",
    )

    assert stream.codec_name is None
    assert stream.reported_frame_count is None
    assert stream.counted_frame_count is None
    assert stream.duration_seconds is None
    assert stream.average_frame_rate is None


def test_stream_metadata_is_immutable() -> None:
    stream = StreamMetadata(
        index=0,
        codec_type="video",
    )

    with pytest.raises(FrozenInstanceError):
        stream.index = 1  # type: ignore[misc]


def test_container_metadata_is_immutable() -> None:
    metadata = MediaMetadata(
        path=Path("video.mp4"),
        format_names=("mp4",),
        streams=(),
    )

    with pytest.raises(FrozenInstanceError):
        metadata.streams = ()  # type: ignore[misc]
