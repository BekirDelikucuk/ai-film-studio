"""Application service for complete storyboard asset validation."""

from dataclasses import dataclass
from pathlib import Path

from ai_film_studio.application.ports import (
    AudioValidator,
    ImageValidator,
    PathResolver,
)
from ai_film_studio.domain.errors import (
    AssetValidationError,
    StoryboardValidationError,
    UnsafePathError,
)
from ai_film_studio.domain.models import Shot, Storyboard


@dataclass(frozen=True, slots=True)
class ValidatedShot:
    """A shot with validated absolute asset paths."""

    shot: Shot
    image_path: Path
    audio_path: Path | None


@dataclass(frozen=True, slots=True)
class ValidatedStoryboard:
    """A storyboard whose assets have passed validation."""

    storyboard: Storyboard
    shots: tuple[ValidatedShot, ...]


class StoryboardValidator:
    """Coordinate complete storyboard asset validation."""

    def __init__(
        self,
        path_resolver: PathResolver,
        image_validator: ImageValidator,
        audio_validator: AudioValidator,
    ) -> None:
        self._path_resolver = path_resolver
        self._image_validator = image_validator
        self._audio_validator = audio_validator

    def validate(
        self,
        storyboard: Storyboard,
    ) -> ValidatedStoryboard:
        """Validate every shot before returning a result."""
        validated_shots = tuple(self._validate_shot(shot) for shot in storyboard.shots)

        return ValidatedStoryboard(
            storyboard=storyboard,
            shots=validated_shots,
        )

    def _validate_shot(
        self,
        shot: Shot,
    ) -> ValidatedShot:
        """Resolve and validate a single shot's assets."""
        try:
            image_path = self._path_resolver.resolve_asset(shot.image_path)
            self._image_validator.validate(image_path)

        except (
            AssetValidationError,
            UnsafePathError,
        ) as exc:
            raise StoryboardValidationError(
                f"Shot '{shot.shot_id}': image validation failed: {exc}"
            ) from exc

        audio_path: Path | None = None

        if shot.audio_path is not None:
            try:
                audio_path = self._path_resolver.resolve_asset(shot.audio_path)

                self._audio_validator.validate(
                    audio_path,
                    duration_frames=shot.duration_frames,
                )

            except (
                AssetValidationError,
                UnsafePathError,
            ) as exc:
                raise StoryboardValidationError(
                    f"Shot '{shot.shot_id}': audio validation failed: {exc}"
                ) from exc

        return ValidatedShot(
            shot=shot,
            image_path=image_path,
            audio_path=audio_path,
        )
