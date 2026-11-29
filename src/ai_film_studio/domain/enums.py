"""Domain enumerations for AI Film Studio."""

from enum import StrEnum


class CameraMotion(StrEnum):
    """Supported cinematic camera movements."""

    STATIC = "static"
    ZOOM_IN = "zoom_in"
    ZOOM_OUT = "zoom_out"
    PAN_LEFT = "pan_left"
    PAN_RIGHT = "pan_right"


class RenderStatus(StrEnum):
    """Lifecycle states of a rendering job."""

    PENDING = "pending"
    VALIDATING = "validating"
    RENDERING = "rendering"
    COMPOSING = "composing"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
