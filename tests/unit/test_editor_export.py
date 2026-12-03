from hashlib import sha256

import pytest

from ai_film_studio.editor_export.package import Asset, publish_package
from ai_film_studio.interfaces.cli_runtime import run_cli


def test_package_copies_verified_bytes_and_protects_existing_destination(tmp_path):
    source = tmp_path / "local.png"
    source.write_bytes(b"fixture bytes")
    asset = Asset(source, "media/shot-001.png", sha256(source.read_bytes()).hexdigest())
    destination = tmp_path / "pilot"
    publish_package(destination, [asset], {"shots": [{"start_frame": 0, "end_frame": 240}]})
    assert (destination / "media/shot-001.png").read_bytes() == source.read_bytes()
    assert (destination / "manifest.json").is_file()
    with pytest.raises(ValueError, match="exists"):
        publish_package(destination, [asset], {"shots": []})


def test_package_rejects_tampered_source_and_parent_traversal(tmp_path):
    source = tmp_path / "local.png"
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="digest"):
        publish_package(tmp_path / "bad", [Asset(source, "shot.png", "a" * 64)], {})
    assert not (tmp_path / "bad").exists()
    with pytest.raises(ValueError, match="relative"):
        publish_package(tmp_path / "traversal", [Asset(source, "../escape.png", "a" * 64)], {})
    assert not (tmp_path / "escape.png").exists()


def test_cli_group_and_missing_request(tmp_path):
    assert run_cli(["editor", "--help"]) == 0
    assert (
        run_cli(
            [
                "editor",
                "export",
                "missing.json",
                "--project-root",
                str(tmp_path),
                "--name",
                "pilot",
            ]
        )
        == 1
    )
