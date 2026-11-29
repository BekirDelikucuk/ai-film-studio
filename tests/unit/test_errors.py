"""Unit tests for domain-specific exceptions."""

import pytest

from ai_film_studio.domain.errors import (
    AssetValidationError,
    CacheError,
    DependencyError,
    FilmStudioError,
    MediaValidationError,
    OutputExistsError,
    RenderError,
    StoryboardValidationError,
    UnsafePathError,
)

ERROR_TYPES: tuple[type[FilmStudioError], ...] = (
    StoryboardValidationError,
    AssetValidationError,
    UnsafePathError,
    RenderError,
    MediaValidationError,
    CacheError,
    OutputExistsError,
    DependencyError,
)


def test_base_error_inheritance() -> None:
    assert issubclass(FilmStudioError, Exception)


@pytest.mark.parametrize("error_type", ERROR_TYPES)
def test_error_inheritance(
    error_type: type[FilmStudioError],
) -> None:
    assert issubclass(error_type, FilmStudioError)


@pytest.mark.parametrize(
    "error_type",
    (FilmStudioError, *ERROR_TYPES),
)
def test_error_message(
    error_type: type[FilmStudioError],
) -> None:
    message = "Example application error"

    with pytest.raises(error_type) as exc_info:
        raise error_type(message)

    assert str(exc_info.value) == message


@pytest.mark.parametrize("error_type", ERROR_TYPES)
def test_error_caught_by_base_class(
    error_type: type[FilmStudioError],
) -> None:
    with pytest.raises(FilmStudioError):
        raise error_type("Test error")
