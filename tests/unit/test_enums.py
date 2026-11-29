"""Unit tests for domain enumerations."""

import pytest

from ai_film_studio.domain.enums import CameraMotion, RenderStatus


def test_camera_motion_values() -> None:
    assert [motion.value for motion in CameraMotion] == [
        "static",
        "zoom_in",
        "zoom_out",
        "pan_left",
        "pan_right",
    ]


def test_render_status_values() -> None:
    assert [status.value for status in RenderStatus] == [
        "pending",
        "validating",
        "rendering",
        "composing",
        "verifying",
        "completed",
        "failed",
        "cancelled",
    ]


@pytest.mark.parametrize("motion", list(CameraMotion))
def test_camera_motion_conversion(motion: CameraMotion) -> None:
    assert CameraMotion(motion.value) is motion


@pytest.mark.parametrize("status", list(RenderStatus))
def test_render_status_conversion(status: RenderStatus) -> None:
    assert RenderStatus(status.value) is status


@pytest.mark.parametrize("value", ["invalid", "", "STATIC"])
def test_camera_motion_rejection(value: str) -> None:
    with pytest.raises(ValueError):
        CameraMotion(value)


@pytest.mark.parametrize("value", ["invalid", "", "COMPLETED"])
def test_render_status_rejection(value: str) -> None:
    with pytest.raises(ValueError):
        RenderStatus(value)
