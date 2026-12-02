"""Tests for the storyboard bounded-context foundation."""

import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE = "ai_film_studio.storyboard"

MODULES = (
    PACKAGE,
    f"{PACKAGE}.domain",
    f"{PACKAGE}.application",
    f"{PACKAGE}.infrastructure",
    f"{PACKAGE}.interfaces",
    f"{PACKAGE}.prompts",
)


@pytest.mark.parametrize("module_name", MODULES)
def test_storyboard_package_import(module_name: str) -> None:
    module = importlib.import_module(module_name)

    assert module.__name__ == module_name


def test_package_imports_without_network() -> None:
    script = """
import importlib
import socket
from unittest.mock import patch


def reject_network(*args, **kwargs):
    raise AssertionError("Network access during package import")


with (
    patch.object(socket.socket, "connect", reject_network),
    patch.object(socket.socket, "connect_ex", reject_network),
    patch.object(socket, "create_connection", reject_network),
    patch.object(socket, "getaddrinfo", reject_network),
    patch.object(socket, "gethostbyname", reject_network),
):
    for name in (
        "ai_film_studio.storyboard",
        "ai_film_studio.storyboard.domain",
        "ai_film_studio.storyboard.application",
        "ai_film_studio.storyboard.infrastructure",
        "ai_film_studio.storyboard.interfaces",
        "ai_film_studio.storyboard.prompts",
    ):
        importlib.import_module(name)
"""

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_domain_dependency_boundaries() -> None:
    domain = importlib.import_module(f"{PACKAGE}.domain")

    assert domain.__file__ is not None

    domain_path = Path(domain.__file__).parent
    files = sorted(domain_path.rglob("*.py"))

    assert files

    forbidden = (
        "ai_film_studio.storyboard.infrastructure",
        "ai_film_studio.storyboard.interfaces",
        "ai_film_studio.storyboard.application",
        "ai_film_studio.infrastructure",
        "ai_film_studio.interfaces",
        "ai_film_studio.application",
        "httpx",
        "typer",
        "rich",
    )

    for path in files:
        tree = ast.parse(
            path.read_text(encoding="utf-8"),
            filename=str(path),
        )

        for node in ast.walk(tree):
            imports: list[str] = []

            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)

            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    relative_package = ".".join(
                        (
                            f"{PACKAGE}.domain",
                            *path.relative_to(domain_path).parts[:-1],
                        )
                    )

                    target = "." * node.level + (node.module or "")

                    resolved = importlib.util.resolve_name(
                        target,
                        relative_package,
                    )
                else:
                    resolved = node.module or ""

                imports.append(resolved)

                imports.extend(f"{resolved}.{alias.name}" for alias in node.names)

            for imported in imports:
                assert not any(
                    imported == prefix or imported.startswith(prefix + ".") for prefix in forbidden
                ), f"{path.name}: forbidden dependency {imported}"
