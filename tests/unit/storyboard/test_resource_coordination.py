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


def test_unconfigured_shared_lock_does_not_block_project_review(tmp_path: Path) -> None:
    module = coordinator()
    review = module.ResourceCoordinator(None)
    with review.project_lock(tmp_path):
        pass
    with pytest.raises(PersistenceError, match="not configured"):
        with review.shared_lock():
            pytest.fail("Shared mode requires per-user state.")


def test_shared_state_must_remain_outside_the_project(tmp_path: Path) -> None:
    module = coordinator()
    with pytest.raises(PersistenceError, match="outside"):
        with module.ResourceCoordinator(tmp_path / "shared").project_lock(tmp_path):
            pytest.fail("Overlapping state should be rejected.")


def test_shared_record_failure_preserves_existing_data(tmp_path: Path, monkeypatch) -> None:
    import os

    module = coordinator()
    module.replace_shared_json(tmp_path, "active-session.json", {"value": 1})

    def denied(*_args):
        raise PermissionError("Injected write denial.")

    with monkeypatch.context() as failed:
        failed.setattr(os, "replace", denied)
        with pytest.raises(PersistenceError):
            module.replace_shared_json(tmp_path, "active-session.json", {"value": 2})
    assert module.read_shared_json(tmp_path, "active-session.json") == {"value": 1}
    with pytest.raises(PersistenceError):
        module.replace_shared_json(tmp_path, "active-session.json", {"value": float("inf")})


@pytest.mark.parametrize("raw", [b"null", b'{"value":1,"value":2}', b"[" * 262145])
def test_invalid_shared_records_never_look_absent(tmp_path: Path, raw: bytes) -> None:
    module = coordinator()
    (tmp_path / "active-session.json").write_bytes(raw)
    with pytest.raises(PersistenceError):
        module.read_shared_json(tmp_path, "active-session.json")
