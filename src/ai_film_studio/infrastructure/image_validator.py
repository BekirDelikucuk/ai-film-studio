"""Local PNG and JPEG image validation."""

import warnings
from pathlib import Path

from PIL import Image

from ai_film_studio.domain.errors import AssetValidationError

MAX_IMAGE_PIXELS = 16_777_216

_SUPPORTED_FORMATS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
}


class PillowImageValidator:
    """Validate local image format, dimensions and integrity."""

    def validate(self, path: Path) -> None:
        """Validate an existing local PNG or JPEG image.

        Raises:
            AssetValidationError: If image validation fails.
        """
        extension = path.suffix.lower()
        expected_format = _SUPPORTED_FORMATS.get(extension)

        if expected_format is None:
            raise AssetValidationError(f"Unsupported image extension: {path}")

        try:
            with warnings.catch_warnings():
                warnings.simplefilter(
                    "error",
                    Image.DecompressionBombWarning,
                )

                with Image.open(
                    path,
                    formats=("PNG", "JPEG"),
                ) as image:
                    self._validate_metadata(
                        image,
                        expected_format,
                        path,
                    )
                    image.verify()

                with Image.open(
                    path,
                    formats=("PNG", "JPEG"),
                ) as image:
                    self._validate_metadata(
                        image,
                        expected_format,
                        path,
                    )
                    image.load()

        except (
            OSError,
            ValueError,
            SyntaxError,
            EOFError,
            Image.DecompressionBombWarning,
            Image.DecompressionBombError,
        ) as exc:
            raise AssetValidationError(f"Invalid or unreadable image: {path}: {exc}") from exc

    def _validate_metadata(
        self,
        image: Image.Image,
        expected_format: str,
        path: Path,
    ) -> None:
        """Validate image metadata before decoding pixels."""
        if image.format != expected_format:
            raise AssetValidationError(f"Image format does not match extension: {path}")

        width, height = image.size

        if width <= 0 or height <= 0:
            raise AssetValidationError(f"Invalid image dimensions: {path}")

        if width * height > MAX_IMAGE_PIXELS:
            raise AssetValidationError(f"Image exceeds pixel limit ({MAX_IMAGE_PIXELS}): {path}")

        if getattr(image, "is_animated", False) or getattr(image, "n_frames", 1) != 1:
            raise AssetValidationError(f"Animated or multi-frame image: {path}")
