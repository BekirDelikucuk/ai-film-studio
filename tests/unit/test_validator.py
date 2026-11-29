"""Unit tests for the storyboard validation service."""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from ai_film_studio.application.validator import (
    StoryboardValidator,
)
from ai_film_studio.domain.errors import (
    AssetValidationError,
    StoryboardValidationError,
    UnsafePathError,
)
from ai_film_studio.domain.models import Shot, Storyboard


class FakePathResolver:
    def __init__(self) -> None:
        self.root = Path.cwd()
        self.calls: list[str] = []

    def resolve_asset(self, relative_path: str) -> Path:
        self.calls.append(relative_path)

        if relative_path == "missing.png":
            raise AssetValidationError("Asset missing.")

        if relative_path == "../unsafe.png":
            raise UnsafePathError("Unsafe path.")

        return self.root / relative_path

    def resolve_output(self, relative_path: str) -> Path:
        raise AssertionError("Output resolution must not be called.")


class FakeImageValidator:
    def __init__(self) -> None:
        self.calls: list[Path] = []

    def validate(self, path: Path) -> None:
        self.calls.append(path)

        if path.name == "invalid.png":
            raise AssetValidationError("Invalid image.")


class FakeAudioValidator:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, int]] = []

    def validate(
        self,
        path: Path,
        *,
        duration_frames: int,
    ) -> None:
        self.calls.append((path, duration_frames))

        if path.name == "invalid.wav":
            raise AssetValidationError("Invalid audio.")


@pytest.fixture
def path_resolver() -> FakePathResolver:
    return FakePathResolver()


@pytest.fixture
def image_validator() -> FakeImageValidator:
    return FakeImageValidator()


@pytest.fixture
def audio_validator() -> FakeAudioValidator:
    return FakeAudioValidator()


@pytest.fixture
def validator(
    path_resolver: FakePathResolver,
    image_validator: FakeImageValidator,
    audio_validator: FakeAudioValidator,
) -> StoryboardValidator:
    return StoryboardValidator(
        path_resolver,
        image_validator,
        audio_validator,
    )


def _shot(
    shot_id: str = "shot-001",
    *,
    image_path: str = "assets/image.png",
    audio_path: str | None = None,
    duration_frames: int = 240,
) -> Shot:
    return Shot(
        shot_id=shot_id,
        image_path=image_path,
        audio_path=audio_path,
        duration_frames=duration_frames,
    )


def _storyboard(*shots: Shot) -> Storyboard:
    return Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-001",
        title="The Last Signal",
        shots=shots,
    )


def test_validate_image_only_shot(
    validator: StoryboardValidator,
    path_resolver: FakePathResolver,
    image_validator: FakeImageValidator,
    audio_validator: FakeAudioValidator,
) -> None:
    storyboard = _storyboard(_shot())

    result = validator.validate(storyboard)

    assert result.storyboard is storyboard
    assert len(result.shots) == 1
    assert result.shots[0].shot == storyboard.shots[0]
    assert result.shots[0].image_path == (path_resolver.root / "assets/image.png")
    assert result.shots[0].audio_path is None
    assert path_resolver.calls == ["assets/image.png"]
    assert image_validator.calls == [result.shots[0].image_path]
    assert audio_validator.calls == []


def test_validate_shot_with_audio(
    validator: StoryboardValidator,
    audio_validator: FakeAudioValidator,
    path_resolver: FakePathResolver,
) -> None:
    storyboard = _storyboard(_shot(audio_path="assets/audio.wav"))

    result = validator.validate(storyboard)

    expected_audio = path_resolver.root / "assets/audio.wav"

    assert result.shots[0].audio_path == expected_audio
    assert audio_validator.calls == [(expected_audio, 240)]


def test_preserves_shot_order(
    validator: StoryboardValidator,
    path_resolver: FakePathResolver,
) -> None:
    storyboard = _storyboard(
        _shot("shot-003", image_path="assets/3.png"),
        _shot("shot-001", image_path="assets/1.png"),
        _shot("shot-002", image_path="assets/2.png"),
    )

    result = validator.validate(storyboard)

    assert [item.shot.shot_id for item in result.shots] == ["shot-003", "shot-001", "shot-002"]

    assert path_resolver.calls == [
        "assets/3.png",
        "assets/1.png",
        "assets/2.png",
    ]


@pytest.mark.parametrize(
    "duration_frames",
    [1, 24, 240, 1440],
)
def test_passes_exact_audio_frame_count(
    validator: StoryboardValidator,
    audio_validator: FakeAudioValidator,
    duration_frames: int,
) -> None:
    storyboard = _storyboard(
        _shot(
            audio_path="assets/audio.wav",
            duration_frames=duration_frames,
        )
    )

    result = validator.validate(storyboard)

    assert audio_validator.calls == [
        (
            result.shots[0].audio_path,
            duration_frames,
        )
    ]


@pytest.mark.parametrize(
    ("image_path", "cause_type"),
    [
        ("missing.png", AssetValidationError),
        ("../unsafe.png", UnsafePathError),
        ("invalid.png", AssetValidationError),
    ],
)
def test_image_error_contains_shot_context(
    validator: StoryboardValidator,
    image_path: str,
    cause_type: type[Exception],
) -> None:
    storyboard = _storyboard(
        _shot(
            "shot-failed",
            image_path=image_path,
        )
    )

    with pytest.raises(
        StoryboardValidationError,
        match="shot-failed.*image validation failed",
    ) as error:
        validator.validate(storyboard)

    assert isinstance(error.value.__cause__, cause_type)


def test_invalid_audio_contains_shot_context(
    validator: StoryboardValidator,
) -> None:
    storyboard = _storyboard(
        _shot(
            "shot-failed",
            audio_path="assets/invalid.wav",
        )
    )

    with pytest.raises(
        StoryboardValidationError,
        match="shot-failed.*audio validation failed",
    ) as error:
        validator.validate(storyboard)

    assert isinstance(
        error.value.__cause__,
        AssetValidationError,
    )


def test_audio_path_resolution_error(
    validator: StoryboardValidator,
) -> None:
    storyboard = _storyboard(_shot(audio_path="../unsafe.png"))

    with pytest.raises(
        StoryboardValidationError,
        match="audio validation failed",
    ) as error:
        validator.validate(storyboard)

    assert isinstance(
        error.value.__cause__,
        UnsafePathError,
    )


def test_stops_after_first_invalid_shot(
    validator: StoryboardValidator,
    path_resolver: FakePathResolver,
    audio_validator: FakeAudioValidator,
) -> None:
    storyboard = _storyboard(
        _shot("shot-001"),
        _shot(
            "shot-002",
            image_path="invalid.png",
            audio_path="assets/audio.wav",
        ),
        _shot("shot-003"),
    )

    with pytest.raises(
        StoryboardValidationError,
        match="shot-002",
    ):
        validator.validate(storyboard)

    assert path_resolver.calls == [
        "assets/image.png",
        "invalid.png",
    ]
    assert audio_validator.calls == []


def test_original_storyboard_is_not_modified(
    validator: StoryboardValidator,
) -> None:
    storyboard = _storyboard(_shot())
    original = storyboard.model_dump_json()

    validator.validate(storyboard)

    assert storyboard.model_dump_json() == original


def test_validated_shots_are_immutable(
    validator: StoryboardValidator,
) -> None:
    result = validator.validate(_storyboard(_shot()))

    assert isinstance(result.shots, tuple)

    with pytest.raises(FrozenInstanceError):
        result.shots[0].image_path = Path("changed.png")  # type: ignore[misc]


def test_validated_storyboard_is_immutable(
    validator: StoryboardValidator,
) -> None:
    result = validator.validate(_storyboard(_shot()))

    with pytest.raises(FrozenInstanceError):
        result.shots = ()  # type: ignore[misc]
