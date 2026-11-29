"""Smoke tests for the AI Film Studio package structure."""

from importlib import import_module

import pytest


@pytest.mark.parametrize(
    "module_name",
    [
        "ai_film_studio",
        "ai_film_studio.domain",
        "ai_film_studio.application",
        "ai_film_studio.infrastructure",
        "ai_film_studio.interfaces",
    ],
)
def test_package_import(module_name: str) -> None:
    """Verify that each application package can be imported."""
    module = import_module(module_name)

    assert module.__name__ == module_name
