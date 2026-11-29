"""Unit tests for application provider contracts."""

from pathlib import Path

import pytest

from ai_film_studio.application.ports import (
    AudioValidator,
    ImageValidator,
    PathResolver,
)
from ai_film_studio.domain.errors import (
    AssetValidationError,
    UnsafePathError,
)


class FakePathResolver:
    """In-memory path resolver for contract tests."""

    def resolve_asset(self, relative_path: str) -> Path:
        if relative_path == "unsafe":
            raise UnsafePathError("Unsafe asset path.")

        if relative_path == "missing":
            raise AssetValidationError("Asset not found.")

        return Path("project") / relative_path

    def resolve_output(self, relative_path: str) -> Path:
        if relative_path == "unsafe":
            raise UnsafePathError("Unsafe output path.")

        return Path("project") / "output" / relative_path


class FakeImageValidator:
    """Image validator without filesystem access."""

    def __init__(self) -> None:
        self.validated_paths: list[Path] = []

    def validate(self, path: Path) -> None:
        if path.name == "invalid.png":
            raise AssetValidationError("Invalid image.")

        self.validated_paths.append(path)


class FakeAudioValidator:
    """Audio validator without filesystem access."""

    def __init__(self) -> None:
        self.calls: list[tuple[Path, int]] = []

    def validate(
        self,
        path: Path,
        *,
        duration_frames: int,
    ) -> None:
        if path.name == "invalid.wav":
            raise AssetValidationError("Invalid audio.")

        self.calls.append((path, duration_frames))


def test_path_resolver_asset_contract() -> None:
    resolver: PathResolver = FakePathResolver()

    result = resolver.resolve_asset("assets/image.png")

    assert result == Path("project/assets/image.png")
    assert isinstance(result, Path)


def test_path_resolver_output_contract() -> None:
    resolver: PathResolver = FakePathResolver()

    result = resolver.resolve_output("pilot.mp4")

    assert result == Path("project/output/pilot.mp4")


def test_unsafe_asset_error_propagates() -> None:
    resolver: PathResolver = FakePathResolver()

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("unsafe")


def test_missing_asset_error_propagates() -> None:
    resolver: PathResolver = FakePathResolver()

    with pytest.raises(AssetValidationError):
        resolver.resolve_asset("missing")


def test_unsafe_output_error_propagates() -> None:
    resolver: PathResolver = FakePathResolver()

    with pytest.raises(UnsafePathError):
        resolver.resolve_output("unsafe")


def test_image_validator_contract() -> None:
    fake = FakeImageValidator()
    validator: ImageValidator = fake

    path = Path("project/assets/image.png")

    validator.validate(path)

    assert fake.validated_paths == [path]


def test_invalid_image_error_propagates() -> None:
    validator: ImageValidator = FakeImageValidator()

    with pytest.raises(AssetValidationError):
        validator.validate(Path("invalid.png"))


def test_audio_validator_contract() -> None:
    fake = FakeAudioValidator()
    validator: AudioValidator = fake

    path = Path("project/assets/audio.wav")

    validator.validate(
        path,
        duration_frames=240,
    )

    assert fake.calls == [(path, 240)]


@pytest.mark.parametrize("duration_frames", [1, 24, 240, 1440])
def test_audio_validator_receives_frame_count(
    duration_frames: int,
) -> None:
    fake = FakeAudioValidator()
    validator: AudioValidator = fake

    path = Path("audio.wav")

    validator.validate(
        path,
        duration_frames=duration_frames,
    )

    assert fake.calls == [(path, duration_frames)]


def test_invalid_audio_error_propagates() -> None:
    validator: AudioValidator = FakeAudioValidator()

    with pytest.raises(AssetValidationError):
        validator.validate(
            Path("invalid.wav"),
            duration_frames=240,
        )
