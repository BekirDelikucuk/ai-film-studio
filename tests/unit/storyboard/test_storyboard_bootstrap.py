"""Production composition creates providers only for provider-backed operations."""

import subprocess
import sys
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock


def test_reads_and_review_do_not_create_a_provider(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.bootstrap")
    creator = Mock(side_effect=AssertionError("Provider constructed during review"))
    factory = module.StoryboardFactory(local_appdata=None, provider_factory=creator)
    assert factory.storage(tmp_path).root == tmp_path
    assert factory.revisions(tmp_path) is not None
    assert factory.editor(tmp_path) is not None
    assert factory.approval(tmp_path) is not None
    creator.assert_not_called()


def test_generation_constructs_a_provider_on_demand(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.bootstrap")
    state = tmp_path / "appdata"
    project = tmp_path / "project"
    state.mkdir()
    project.mkdir()
    creator = Mock()
    factory = module.StoryboardFactory(local_appdata=str(state), provider_factory=creator)
    creator.assert_not_called()
    assert factory.generation(project) is not None
    creator.assert_called_once()


def test_fresh_cli_import_and_help_do_not_access_the_network() -> None:
    script = """
import socket
from unittest.mock import patch

def forbidden(*_args, **_kwargs):
    raise AssertionError("CLI import attempted network access")

with (
    patch.object(socket.socket, "connect", forbidden),
    patch.object(socket.socket, "connect_ex", forbidden),
    patch.object(socket, "create_connection", forbidden),
    patch.object(socket, "getaddrinfo", forbidden),
):
    from ai_film_studio.interfaces.cli_runtime import run_cli
    raise SystemExit(run_cli(["storyboard", "--help"]))
"""
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, check=False, timeout=20
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
