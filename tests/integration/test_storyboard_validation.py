"""Integration tests for real local storyboard validation."""

import wave
from pathlib import Path

import pytest
from PIL import Image

from ai_film_studio.application.validator import (
    StoryboardValidator,
)
from ai_film_studio.domain.errors import (
    StoryboardValidationError,
)
from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.infrastructure.audio_validator import (
    WaveAudioValidator,
)
from ai_film_studio.infrastructure.filesystem import (
    LocalPathResolver,
)
from ai_film_studio.infrastructure.image_validator import (
    PillowImageValidator,
)


@pytest.fixture
def local_validator(
    tmp_path: Path,
) -> StoryboardValidator:
    assets = tmp_path / "assets"
    output = tmp_path / "output"

    assets.mkdir()
    output.mkdir()

    with Image.new(
        "RGB",
        (64, 64),
        "blue",
    ) as image:
        image.save(assets / "image.png")

    with wave.open(
        str(assets / "audio.wav"),
        "wb",
    ) as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24_000)
        audio.writeframes(bytes(48_000))

    return StoryboardValidator(
        LocalPathResolver(
            tmp_path,
            assets,
            output,
        ),
        PillowImageValidator(),
        WaveAudioValidator(),
    )


def _storyboard(
    *,
    image_path: str = "assets/image.png",
    audio_path: str | None = "assets/audio.wav",
    duration_frames: int = 24,
) -> Storyboard:
    return Storyboard(
        schema_version="1.0",
        storyboard_id="integration-001",
        title="Local validation test",
        shots=(
            Shot(
                shot_id="shot-001",
                image_path=image_path,
                audio_path=audio_path,
                duration_frames=duration_frames,
            ),
        ),
    )


def test_real_image_and_audio_validation(
    local_validator: StoryboardValidator,
    tmp_path: Path,
) -> None:
    result = local_validator.validate(_storyboard())

    assert len(result.shots) == 1
    assert result.shots[0].image_path == (tmp_path / "assets/image.png").resolve()
    assert result.shots[0].audio_path == (tmp_path / "assets/audio.wav").resolve()


def test_real_image_without_audio(
    local_validator: StoryboardValidator,
) -> None:
    result = local_validator.validate(_storyboard(audio_path=None))

    assert result.shots[0].audio_path is None


def test_real_missing_image_rejected(
    local_validator: StoryboardValidator,
) -> None:
    with pytest.raises(
        StoryboardValidationError,
        match="image validation failed",
    ):
        local_validator.validate(
            _storyboard(
                image_path="assets/missing.png",
            )
        )


def test_real_corrupted_image_rejected(
    local_validator: StoryboardValidator,
    tmp_path: Path,
) -> None:
    path = tmp_path / "assets/image.png"
    path.write_bytes(b"Invalid image.")

    with pytest.raises(
        StoryboardValidationError,
        match="image validation failed",
    ):
        local_validator.validate(_storyboard())


def test_real_audio_too_long_rejected(
    local_validator: StoryboardValidator,
) -> None:
    with pytest.raises(
        StoryboardValidationError,
        match="audio validation failed",
    ):
        local_validator.validate(_storyboard(duration_frames=23))


def test_real_unsafe_path_rejected(
    local_validator: StoryboardValidator,
) -> None:
    with pytest.raises(
        StoryboardValidationError,
        match="image validation failed",
    ):
        local_validator.validate(
            _storyboard(
                image_path="../outside.png",
            )
        )


def test_validation_creates_no_output(
    local_validator: StoryboardValidator,
    tmp_path: Path,
) -> None:
    local_validator.validate(_storyboard())

    assert list((tmp_path / "output").iterdir()) == []
