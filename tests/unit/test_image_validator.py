"""Unit tests for local image validation."""

from pathlib import Path

import pytest
from PIL import Image

from ai_film_studio.application.ports import ImageValidator
from ai_film_studio.domain.errors import AssetValidationError
from ai_film_studio.infrastructure import image_validator
from ai_film_studio.infrastructure.image_validator import (
    PillowImageValidator,
)


@pytest.fixture
def validator() -> PillowImageValidator:
    return PillowImageValidator()


@pytest.mark.parametrize(
    ("filename", "image_format", "mode"),
    [
        ("image.png", "PNG", "RGB"),
        ("image.PNG", "PNG", "RGB"),
        ("image.jpg", "JPEG", "RGB"),
        ("image.jpeg", "JPEG", "RGB"),
        ("image.JPG", "JPEG", "RGB"),
        ("image.JPEG", "JPEG", "RGB"),
        ("transparent.png", "PNG", "RGBA"),
        ("grayscale.png", "PNG", "L"),
        ("grayscale.jpg", "JPEG", "L"),
        ("My Image.png", "PNG", "RGB"),
        ("çekim.png", "PNG", "RGB"),
    ],
)
def test_valid_images(
    tmp_path: Path,
    validator: PillowImageValidator,
    filename: str,
    image_format: str,
    mode: str,
) -> None:
    path = tmp_path / filename

    with Image.new(mode, (64, 64)) as image:
        image.save(path, format=image_format)

    validator.validate(path)


def test_validator_satisfies_protocol(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (32, 32)) as image:
        image.save(path)

    provider: ImageValidator = validator
    provider.validate(path)


@pytest.mark.parametrize(
    ("filename", "image_format"),
    [
        ("image.gif", "GIF"),
        ("image.bmp", "BMP"),
        ("image.webp", "WEBP"),
        ("image.tiff", "TIFF"),
    ],
)
def test_unsupported_formats(
    tmp_path: Path,
    validator: PillowImageValidator,
    filename: str,
    image_format: str,
) -> None:
    path = tmp_path / filename

    with Image.new("RGB", (32, 32)) as image:
        image.save(path, format=image_format)

    with pytest.raises(AssetValidationError):
        validator.validate(path)


@pytest.mark.parametrize(
    ("filename", "actual_format"),
    [
        ("image.png", "JPEG"),
        ("image.jpg", "PNG"),
        ("image.jpeg", "PNG"),
        ("image.png", "GIF"),
        ("image.jpg", "BMP"),
    ],
)
def test_format_mismatch_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
    filename: str,
    actual_format: str,
) -> None:
    path = tmp_path / filename

    with Image.new("RGB", (32, 32)) as image:
        image.save(path, format=actual_format)

    with pytest.raises(AssetValidationError):
        validator.validate(path)


@pytest.mark.parametrize("extension", [".png", ".jpg", ".jpeg"])
def test_empty_images_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
    extension: str,
) -> None:
    path = tmp_path / f"empty{extension}"
    path.write_bytes(b"")

    with pytest.raises(AssetValidationError):
        validator.validate(path)


@pytest.mark.parametrize("extension", [".png", ".jpg"])
def test_corrupted_images_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
    extension: str,
) -> None:
    path = tmp_path / f"corrupted{extension}"
    path.write_bytes(b"This is not an image.")

    with pytest.raises(AssetValidationError):
        validator.validate(path)


@pytest.mark.parametrize(
    ("extension", "image_format"),
    [
        (".png", "PNG"),
        (".jpg", "JPEG"),
    ],
)
def test_truncated_images_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
    extension: str,
    image_format: str,
) -> None:
    path = tmp_path / f"truncated{extension}"

    with Image.new("RGB", (256, 256), "red") as image:
        image.save(path, format=image_format)

    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])

    with pytest.raises(AssetValidationError):
        validator.validate(path)


def test_missing_image_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    with pytest.raises(AssetValidationError):
        validator.validate(tmp_path / "missing.png")


def test_directory_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "directory.png"
    path.mkdir()

    with pytest.raises(AssetValidationError):
        validator.validate(path)


def test_missing_extension_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "image"

    with Image.new("RGB", (32, 32)) as image:
        image.save(path, format="PNG")

    with pytest.raises(AssetValidationError):
        validator.validate(path)


def test_pixel_limit_exceeded(
    tmp_path: Path,
    validator: PillowImageValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "large.png"

    with Image.new("RGB", (101, 100)) as image:
        image.save(path)

    monkeypatch.setattr(
        image_validator,
        "MAX_IMAGE_PIXELS",
        10_000,
    )

    with pytest.raises(
        AssetValidationError,
        match="pixel limit",
    ):
        validator.validate(path)


def test_exact_pixel_limit_accepted(
    tmp_path: Path,
    validator: PillowImageValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (100, 100)) as image:
        image.save(path)

    monkeypatch.setattr(
        image_validator,
        "MAX_IMAGE_PIXELS",
        10_000,
    )

    validator.validate(path)


def test_animated_png_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "animated.png"

    with (
        Image.new("RGB", (32, 32), "red") as first,
        Image.new("RGB", (32, 32), "blue") as second,
    ):
        first.save(
            path,
            format="PNG",
            save_all=True,
            append_images=[second],
            duration=100,
            loop=0,
        )

    with pytest.raises(AssetValidationError):
        validator.validate(path)


def test_decompression_bomb_warning_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (100, 100)) as image:
        image.save(path)

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 7500)

    with pytest.raises(AssetValidationError):
        validator.validate(path)


def test_decompression_bomb_error_rejected(
    tmp_path: Path,
    validator: PillowImageValidator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (100, 100)) as image:
        image.save(path)

    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 4000)

    with pytest.raises(AssetValidationError):
        validator.validate(path)


def test_source_image_is_not_modified(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (64, 64)) as image:
        image.save(path)

    original = path.read_bytes()

    validator.validate(path)

    assert path.read_bytes() == original


def test_global_pillow_limit_is_preserved(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (32, 32)) as image:
        image.save(path)

    original_limit = Image.MAX_IMAGE_PIXELS

    validator.validate(path)

    assert Image.MAX_IMAGE_PIXELS == original_limit


def test_image_resources_are_closed(
    tmp_path: Path,
    validator: PillowImageValidator,
) -> None:
    path = tmp_path / "image.png"

    with Image.new("RGB", (32, 32)) as image:
        image.save(path)

    validator.validate(path)

    path.unlink()

    assert not path.exists()
