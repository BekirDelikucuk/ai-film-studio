"""Tests for safe composition timestamp correction."""

from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
)
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)


@pytest.fixture
def environment(tmp_path):

    verifier = FFmpegVideoCompositionVerifier(
        tmp_path / "ffmpeg.exe",
        tmp_path / "ffprobe.exe",
        Mock(),
        Mock(),
        Mock(),
    )

    stream = {
        "time_base": "1/24000",
        "nb_read_frames": "4",
    }

    packets = [
        {"pts": 0, "dts": -2000},
        {"pts": 3008, "dts": -1008},
        {"pts": 992, "dts": 0},
        {"pts": 2008, "dts": 992},
    ]

    verifier._inspect_video = Mock(return_value=(stream, packets))

    return verifier, stream, packets, tmp_path / "uncorrected.mp4"


def test_valid_b_frame_preflight(environment):

    verifier, _, _, path = environment

    verifier.validate_uncorrected(
        path,
        total_frames=4,
    )


@pytest.mark.parametrize(
    "offset",
    [-24, -16, -8, 0, 8, 16, 24],
)
def test_timestamp_tolerance_boundary(environment, offset):
    verifier, _, packets, path = environment

    packets[1]["pts"] = 3000 + offset

    verifier.validate_uncorrected(
        path,
        total_frames=4,
    )


@pytest.mark.parametrize(
    "offset",
    [-100, -25, 25, 100, 499, 500],
)
def test_unsafe_pts_correction(environment, offset):
    verifier, _, packets, path = environment

    packets[1]["pts"] = 3000 + offset

    with pytest.raises(
        MediaValidationError,
        match="Unsafe presentation",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


@pytest.mark.parametrize(
    "offset",
    [-100, -25, 25, 100],
)
def test_unsafe_dts_correction(environment, offset):
    verifier, _, packets, path = environment

    packets[1]["dts"] = -1000 + offset

    with pytest.raises(
        MediaValidationError,
        match="Unsafe decoding",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


@pytest.mark.parametrize(
    "time_base",
    ["1/1000", "1/48000", "0/0", None],
)
def test_invalid_preflight_time_base(environment, time_base):
    verifier, stream, _, path = environment

    stream["time_base"] = time_base

    with pytest.raises(MediaValidationError):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, 4.0],
)
def test_invalid_expected_frame_count(environment, frames):
    verifier, _, _, path = environment

    with pytest.raises(
        MediaValidationError,
        match="positive integer",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=frames,
        )

    verifier._inspect_video.assert_not_called()


def test_probe_frame_count_mismatch(environment):

    verifier, stream, _, path = environment

    stream["nb_read_frames"] = "3"

    with pytest.raises(
        MediaValidationError,
        match="frame count mismatch",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_packet_count_mismatch(environment):

    verifier, _, packets, path = environment

    packets.pop()

    with pytest.raises(
        MediaValidationError,
        match="frame count mismatch",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_duplicate_aligned_pts(environment):

    verifier, _, packets, path = environment

    packets[2]["pts"] = 3000

    with pytest.raises(
        MediaValidationError,
        match="cannot be aligned safely",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_missing_presentation_position(environment):

    verifier, _, packets, path = environment

    packets[1]["pts"] = 4000

    with pytest.raises(
        MediaValidationError,
        match="cannot be aligned safely",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_duplicate_aligned_dts(environment):

    verifier, _, packets, path = environment

    packets[2]["dts"] = -1000

    with pytest.raises(
        MediaValidationError,
        match="non-monotonic DTS",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_decreasing_aligned_dts(environment):

    verifier, _, packets, path = environment

    packets[2]["dts"] = -3000

    with pytest.raises(
        MediaValidationError,
        match="non-monotonic DTS",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_dts_exceeds_pts(environment):

    verifier, _, packets, path = environment

    packets[2]["dts"] = 2000

    with pytest.raises(
        MediaValidationError,
        match="DTS would exceed PTS",
    ):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


@pytest.mark.parametrize("field", ["pts", "dts"])
def test_missing_timestamp(environment, field):

    verifier, _, packets, path = environment

    del packets[1][field]

    with pytest.raises(MediaValidationError):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
        )


def test_pre_cancelled(environment):

    verifier, _, _, path = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
            cancel_event=event,
        )

    verifier._inspect_video.assert_not_called()


def test_mid_loop_cancellation(environment):

    verifier, _, _, path = environment

    event = Mock(spec=Event)

    event.is_set.side_effect = [
        False,
        False,
        False,
        True,
    ]

    with pytest.raises(ProcessCancelledError):
        verifier.validate_uncorrected(
            path,
            total_frames=4,
            cancel_event=event,
        )
