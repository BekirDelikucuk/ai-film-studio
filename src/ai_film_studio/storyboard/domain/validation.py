"""Shared validation primitives for storyboard documents."""

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints

from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.json_codec import normalize_text


def _normalize_prose(value: object) -> object:
    if not isinstance(value, str):
        return value
    try:
        return normalize_text(value)
    except CreativeValidationError as exc:
        raise ValueError(str(exc)) from exc


def freeze_array(value: object) -> object:
    if isinstance(value, list):
        return tuple(value)
    return value


SafeIdentifier = Annotated[
    str,
    StringConstraints(min_length=1, max_length=64, pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$"),
]
Sha256 = Annotated[str, StringConstraints(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")]
Prose = Annotated[str, BeforeValidator(_normalize_prose)]


class StoryboardDocument(BaseModel):
    """Immutable domain data validated at the storyboard boundary."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        revalidate_instances="always",
        validate_default=True,
    )
