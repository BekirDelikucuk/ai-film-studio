"""Windows process contention and local shared-state tests."""

import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest

from ai_film_studio.storyboard.domain.errors import PersistenceError, ResourceBusyError


def coordinator():
    return import_module("ai_film_studio.storyboard.infrastructure.resource_coordination")


def test_shared_directory_requires_an_existing_absolute_localappdata(tmp_path: Path) -> None:
    assert coordinator().shared_state_directory(str(tmp_path)) == (
        tmp_path / "AI Film Studio" / "storyboard"
    )
    for invalid in (None, "", "relative", str(tmp_path / "missing")):
        with pytest.raises(PersistenceError, match="LOCALAPPDATA"):
            coordinator().shared_state_directory(invalid)


def test_shared_lock_excludes_an_independent_process(tmp_path: Path) -> None:
    module = coordinator()
    locks = module.ResourceCoordinator(tmp_path / "shared")
    code = """
import sys
from pathlib import Path
from ai_film_studio.storyboard.domain.errors import ResourceBusyError
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
try:
    with ResourceCoordinator(Path(sys.argv[1])).shared_lock():
        pass
except ResourceBusyError:
    raise SystemExit(7)
"""

    def child() -> int:
        return subprocess.run(
            [sys.executable, "-c", code, str(tmp_path / "shared")],
            capture_output=True,
            check=False,
            timeout=15,
        ).returncode

    with locks.shared_lock():
        assert child() == 7
    assert child() == 0


def test_project_lock_precedes_shared_lock(tmp_path: Path) -> None:
    locks = coordinator().ResourceCoordinator(tmp_path / "shared")
    project = tmp_path / "project"
    project.mkdir()
    with locks.project_lock(project):
        with pytest.raises(ResourceBusyError):
            with locks.project_and_shared(project):
                pytest.fail("Mutations require the project lock.")
        with locks.shared_lock():
            pass


def test_atomic_shared_state_round_trip(tmp_path: Path) -> None:
    module = coordinator()
    state = tmp_path / "shared"
    with module.ResourceCoordinator(state).shared_lock():
        module.replace_shared_json(state, "active-session.json", {"status": "active"})
        module.replace_shared_json(state, "active-session.json", {"status": "cleaning"})
        assert module.read_shared_json(state, "active-session.json") == {"status": "cleaning"}
    with pytest.raises(PersistenceError):
        module.replace_shared_json(state, "../escaped.json", {})
    assert not (tmp_path / "escaped.json").exists()
