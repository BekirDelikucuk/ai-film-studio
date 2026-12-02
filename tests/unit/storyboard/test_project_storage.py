"""Tests for bounded, authorized and atomic project storage."""

from importlib import import_module
from pathlib import Path

import pytest

from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.domain.json_codec import MAX_DOCUMENT_BYTES


def storage(root: Path):
    module = import_module("ai_film_studio.storyboard.infrastructure.project_storage")
    return module.ProjectStorage(root)


@pytest.mark.parametrize(
    "reference",
    [
        "../outside.json",
        "/absolute.json",
        "C:/outside.json",
        "//server/share/data.json",
        ".storyboard/../outside.json",
        ".storyboard//data.json",
        ".storyboard/con.json",
        ".storyboard/file.json.",
        ".storyboard/file.json:stream",
    ],
)
def test_rejects_unsafe_paths(tmp_path: Path, reference: str) -> None:
    with pytest.raises(PersistenceError):
        storage(tmp_path).replace_json(reference, {})


def test_input_read_is_allowed_but_unmanaged_mutation_is_protected(tmp_path: Path) -> None:
    (tmp_path / "brief.json").write_bytes(b'{"title":"Pilot"}')
    project = storage(tmp_path)
    assert project.read_json("brief.json") == {"title": "Pilot"}
    with pytest.raises(ProtectedOutputError):
        project.replace_json("brief.json", {})


def test_size_limit_and_replace_failure_preserve_previous_content(
    tmp_path: Path, monkeypatch
) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.project_storage")
    project = module.ProjectStorage(tmp_path)
    reference = ".storyboard/executions/current.json"
    project.replace_json(reference, {"stage": "original"})
    with pytest.raises(PersistenceError):
        project.replace_json(reference, {"text": "x" * MAX_DOCUMENT_BYTES})
    assert project.read_json(reference) == {"stage": "original"}

    def fail(*args) -> None:
        raise PermissionError("Simulated denial")

    monkeypatch.setattr(module.os, "replace", fail)
    with pytest.raises(PersistenceError):
        project.replace_json(reference, {"stage": "replacement"})
    assert project.read_json(reference) == {"stage": "original"}


def test_immutable_file_and_directory_never_overwrite(tmp_path: Path) -> None:
    project = storage(tmp_path)
    reference = ".storyboard/stages/stage.json"
    project.publish_json(reference, {"stage": "original"})
    with pytest.raises(ProtectedOutputError):
        project.publish_json(reference, {"stage": "replacement"})
    assert project.read_json(reference) == {"stage": "original"}

    revision = "creative/revisions/rev-1"
    project.publish_directory(revision, {"content.json": b'{"title":"Pilot"}'})
    with pytest.raises(ProtectedOutputError):
        project.publish_directory(revision, {"content.json": b"{}"})
    with pytest.raises(ProtectedOutputError):
        project.replace_json(revision + "/content.json", {})
    assert project.read_json(revision + "/content.json") == {"title": "Pilot"}


def test_reparse_paths_are_rejected(tmp_path: Path) -> None:
    target = tmp_path / "outside"
    target.mkdir()
    managed = tmp_path / ".storyboard"
    try:
        managed.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlink creation is unavailable to this account.")
    with pytest.raises(PersistenceError):
        storage(tmp_path).replace_json(".storyboard/executions/record.json", {})
    assert not (target / "executions" / "record.json").exists()


def test_oversized_read_and_non_json_objects_fail_at_the_boundary(tmp_path: Path) -> None:
    project = storage(tmp_path)
    (tmp_path / "large.json").write_bytes(b"x" * (MAX_DOCUMENT_BYTES + 1))
    with pytest.raises(PersistenceError, match="byte limit"):
        project.read_bytes("large.json")
    (tmp_path / "bad.json").write_bytes(b'{"x":1,"x":2}')
    with pytest.raises(PersistenceError, match="Invalid project JSON"):
        project.read_json("bad.json")
    with pytest.raises(PersistenceError, match="serialize"):
        project.publish_json(".storyboard/invalid.json", {"x": float("nan")})


@pytest.mark.parametrize(
    "files",
    [{}, {"a.json": b"{}", "A.json": b"{}"}, {"../escape.json": b"{}"}],
)
def test_directory_rejects_empty_or_unsafe_entries(tmp_path: Path, files: dict[str, bytes]) -> None:
    with pytest.raises(PersistenceError):
        storage(tmp_path).publish_directory("creative/revisions/rev-1", files)


def test_network_and_missing_roots_are_rejected(tmp_path: Path) -> None:
    for root in (tmp_path / "missing", Path("//server/share/project"), Path("relative")):
        with pytest.raises(PersistenceError):
            storage(root)
