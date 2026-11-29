"""Unit tests for the final video output profile."""

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.models import OutputProfile


def test_default_output_profile() -> None:
    profile = OutputProfile()

    assert profile.model_dump() == {
        "width": 1920,
        "height": 1080,
        "fps": 24,
        "container": "mp4",
        "video_codec": "h264",
        "video_encoder": "libx264",
        "pixel_format": "yuv420p",
        "audio_codec": "aac",
        "audio_sample_rate": 48000,
        "audio_channels": 2,
        "crf": 20,
        "preset": "fast",
    }


@pytest.mark.parametrize("crf", [0, 18, 20, 28, 51])
def test_valid_crf(crf: int) -> None:
    assert OutputProfile(crf=crf).crf == crf


@pytest.mark.parametrize("crf", [-1, 52, 100])
def test_invalid_crf(crf: int) -> None:
    with pytest.raises(ValidationError):
        OutputProfile(crf=crf)


@pytest.mark.parametrize(
    "preset",
    [
        "ultrafast",
        "superfast",
        "veryfast",
        "faster",
        "fast",
        "medium",
        "slow",
        "slower",
        "veryslow",
    ],
)
def test_valid_preset(preset: str) -> None:
    profile = OutputProfile.model_validate(
        {"preset": preset},
    )

    assert profile.preset == preset


@pytest.mark.parametrize(
    "preset",
    ["invalid", "", "FAST"],
)
def test_invalid_preset(preset: str) -> None:
    with pytest.raises(ValidationError):
        OutputProfile.model_validate(
            {"preset": preset},
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("width", 1280),
        ("height", 720),
        ("fps", 30),
        ("container", "mkv"),
        ("video_codec", "hevc"),
        ("video_encoder", "h264_nvenc"),
        ("pixel_format", "rgb24"),
        ("audio_codec", "pcm_s16le"),
        ("audio_sample_rate", 44100),
        ("audio_channels", 1),
    ],
)
def test_fixed_fields_reject_changes(
    field: str,
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        OutputProfile.model_validate(
            {field: value},
        )


def test_unknown_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        OutputProfile.model_validate(
            {"unknown_field": True},
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("crf", "20"),
        ("crf", 20.5),
        ("crf", True),
        ("width", "1920"),
        ("fps", "24"),
        ("preset", 123),
    ],
)
def test_invalid_field_types(
    field: str,
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        OutputProfile.model_validate(
            {field: value},
        )


def test_output_profile_is_immutable() -> None:
    profile = OutputProfile()

    with pytest.raises(ValidationError):
        profile.crf = 25

    assert profile.crf == 20


def test_json_round_trip() -> None:
    profile = OutputProfile(
        crf=18,
        preset="medium",
    )

    restored = OutputProfile.model_validate_json(
        profile.model_dump_json(),
    )

    assert restored == profile
