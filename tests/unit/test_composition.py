"""Unit tests for composition domain descriptors."""

from dataclasses import FrozenInstanceError
from fractions import Fraction
from pathlib import Path

import pytest

from ai_film_studio.domain.composition import CompositionClip


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 24, 120, 240, 14400],
)
def test_valid_frame_counts(frames):
    clip = CompositionClip(
        path=Path("shot.mkv"),
        frame_count=frames,
    )

    assert clip.frame_count == frames
    assert clip.duration_seconds == Fraction(frames, 24)


@pytest.mark.parametrize(
    "frames",
    [
        0,
        -1,
        -240,
        True,
        False,
        1.0,
        24.5,
        "240",
        None,
        [],
        {},
    ],
)
def test_invalid_frame_counts(frames):
    with pytest.raises(ValueError, match="positive integer"):
        CompositionClip(
            path=Path("shot.mkv"),
            frame_count=frames,
        )


@pytest.mark.parametrize(
    "path",
    [
        "shot.mkv",
        "",
        None,
        123,
        [],
        {},
    ],
)
def test_invalid_path_types(path):
    with pytest.raises(ValueError, match="must be a Path"):
        CompositionClip(
            path=path,
            frame_count=24,
        )


def test_exact_fractional_duration():
    clip = CompositionClip(
        path=Path("fractional.mkv"),
        frame_count=13,
    )

    assert isinstance(clip.duration_seconds, Fraction)

    assert clip.duration_seconds == Fraction(13, 24)


def test_frame_count_is_immutable():
    clip = CompositionClip(
        path=Path("shot.mkv"),
        frame_count=24,
    )

    with pytest.raises(FrozenInstanceError):
        clip.frame_count = 48


def test_path_is_immutable():
    clip = CompositionClip(
        path=Path("shot.mkv"),
        frame_count=24,
    )

    with pytest.raises(FrozenInstanceError):
        clip.path = Path("other.mkv")


def test_value_equality():
    first = CompositionClip(Path("shot.mkv"), 24)
    second = CompositionClip(Path("shot.mkv"), 24)

    assert first == second
    assert hash(first) == hash(second)


def test_distinct_frame_counts():
    first = CompositionClip(Path("shot.mkv"), 24)
    second = CompositionClip(Path("shot.mkv"), 48)

    assert first != second


def test_distinct_paths():
    first = CompositionClip(Path("a.mkv"), 24)
    second = CompositionClip(Path("b.mkv"), 24)

    assert first != second


def test_descriptor_does_not_require_existing_file(tmp_path):
    path = tmp_path / "missing.mkv"

    assert not path.exists()

    clip = CompositionClip(path, 24)

    assert clip.path == path
    assert not path.exists()


def test_ordered_sequence_duration():
    clips = (
        CompositionClip(Path("a.mkv"), 1),
        CompositionClip(Path("b.mkv"), 2),
        CompositionClip(Path("c.mkv"), 13),
    )

    total_frames = sum(clip.frame_count for clip in clips)

    total_duration = sum(
        (clip.duration_seconds for clip in clips),
        Fraction(0),
    )

    assert total_frames == 16
    assert total_duration == Fraction(2, 3)


def test_long_storyboard_exact_duration():
    clips = (CompositionClip(Path("shot.mkv"), 1),) * 14400

    total_duration = sum(
        (clip.duration_seconds for clip in clips),
        Fraction(0),
    )

    assert total_duration == Fraction(600)
