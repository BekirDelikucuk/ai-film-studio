"""Permanent tests for bounded local storyboard loading."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from ai_film_studio.domain.errors import (
    StoryboardValidationError,
    UnsafePathError,
)
from ai_film_studio.infrastructure.storyboard_loader import (
    MAX_STORYBOARD_BYTES,
    LocalStoryboardLoader,
)


@pytest.fixture
def document():
    return {
        "schema_version": "1.0",
        "storyboard_id": "loader-test",
        "title": "The Last Signal",
        "shots": [
            {
                "shot_id": "shot-001",
                "image_path": "assets/shot-001.png",
                "audio_path": None,
                "duration_frames": 240,
                "camera_motion": "static",
            }
        ],
    }


@pytest.fixture
def loader():
    return LocalStoryboardLoader()


@pytest.fixture
def storyboard_file(tmp_path, document):
    path = tmp_path.resolve() / "storyboard.json"

    path.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    return path


def test_load_valid_storyboard(loader, storyboard_file):
    result = loader.load(storyboard_file)

    assert result.storyboard_id == "loader-test"
    assert result.title == "The Last Signal"
    assert result.shot_count == 1
    assert result.total_frames == 240
    assert result.total_duration_seconds == 10


def test_utf8_bom_supported(loader, storyboard_file, document):
    storyboard_file.write_text(
        json.dumps(document),
        encoding="utf-8-sig",
    )

    assert loader.load(storyboard_file).total_frames == 240


def test_unicode_title_preserved(loader, storyboard_file, document):
    document["title"] = "Turkish: \u0130stanbul \u00e7 \u015f"

    storyboard_file.write_text(
        json.dumps(
            document,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert loader.load(storyboard_file).title == document["title"]


def test_relative_path_supported(loader, storyboard_file, monkeypatch):
    monkeypatch.chdir(storyboard_file.parent)

    result = loader.load(Path("storyboard.json"))

    assert result.total_frames == 240


def test_uppercase_json_extension(loader, storyboard_file):
    target = storyboard_file.with_name("another.JSON")

    storyboard_file.rename(target)

    assert loader.load(target).shot_count == 1


def test_loader_preserves_source_bytes(loader, storyboard_file):
    before = storyboard_file.read_bytes()

    loader.load(storyboard_file)

    assert storyboard_file.read_bytes() == before


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b" ",
        b"{",
        b'{"broken":}',
        b"[]",
        b"null",
        b"true",
        b"123",
        b'"text"',
        b"\xff\xfe\xff",
        b"{} {}",
    ],
)
def test_invalid_json_rejected(loader, storyboard_file, content):
    storyboard_file.write_bytes(content)

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)


@pytest.mark.parametrize(
    "constant",
    ["NaN", "Infinity", "-Infinity"],
)
def test_nonstandard_constants_rejected(loader, storyboard_file, document, constant):
    content = json.dumps(document).replace(
        '"duration_frames": 240',
        f'"duration_frames": {constant}',
    )

    storyboard_file.write_text(
        content,
        encoding="utf-8",
    )

    with pytest.raises(
        StoryboardValidationError,
        match="Unsupported JSON constant",
    ):
        loader.load(storyboard_file)


def test_duplicate_root_keys_rejected(loader, storyboard_file, document):
    content = json.dumps(document).replace(
        '"schema_version": "1.0"',
        ('"schema_version": "1.0", "schema_version": "1.0"'),
        1,
    )

    storyboard_file.write_text(
        content,
        encoding="utf-8",
    )

    with pytest.raises(
        StoryboardValidationError,
        match="Duplicate JSON object key",
    ):
        loader.load(storyboard_file)


def test_duplicate_nested_keys_rejected(loader, storyboard_file, document):
    content = json.dumps(document).replace(
        '"duration_frames": 240',
        ('"duration_frames": 240, "duration_frames": 480'),
        1,
    )

    storyboard_file.write_text(
        content,
        encoding="utf-8",
    )

    with pytest.raises(
        StoryboardValidationError,
        match="Duplicate JSON object key",
    ):
        loader.load(storyboard_file)


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, False, 240.0, "240", None],
)
def test_invalid_frame_counts_rejected(loader, storyboard_file, document, frames):
    document["shots"][0]["duration_frames"] = frames

    storyboard_file.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)


@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "storyboard_id",
        "title",
        "shots",
    ],
)
def test_missing_required_fields_rejected(loader, storyboard_file, document, field):
    del document[field]

    storyboard_file.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)


def test_unknown_root_field_rejected(loader, storyboard_file, document):
    document["unexpected"] = True

    storyboard_file.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)


def test_unknown_shot_field_rejected(loader, storyboard_file, document):
    document["shots"][0]["unexpected"] = True

    storyboard_file.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)


def test_duplicate_shot_ids_rejected(loader, storyboard_file, document):
    document["shots"].append(dict(document["shots"][0]))

    storyboard_file.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)


def test_oversized_file_rejected(loader, storyboard_file):
    storyboard_file.write_bytes(b" " * (MAX_STORYBOARD_BYTES + 1))

    with pytest.raises(
        StoryboardValidationError,
        match="4 MiB",
    ):
        loader.load(storyboard_file)


def test_exact_size_limit_supported(loader, storyboard_file, document):
    content = json.dumps(document).encode("utf-8")

    content += b" " * (MAX_STORYBOARD_BYTES - len(content))

    storyboard_file.write_bytes(content)

    assert loader.load(storyboard_file).total_frames == 240


def test_missing_file_rejected(loader, tmp_path):
    with pytest.raises(StoryboardValidationError):
        loader.load(tmp_path / "missing.json")


def test_wrong_extension_rejected(loader, storyboard_file):
    target = storyboard_file.with_suffix(".txt")

    storyboard_file.rename(target)

    with pytest.raises(
        StoryboardValidationError,
        match="extension",
    ):
        loader.load(target)


def test_directory_rejected(loader, tmp_path):
    directory = tmp_path / "directory.json"
    directory.mkdir()

    with pytest.raises(UnsafePathError):
        loader.load(directory)


@pytest.mark.parametrize(
    "value",
    [None, True, 123, "storyboard.json"],
)
def test_non_path_arguments_rejected(loader, value):
    with pytest.raises(StoryboardValidationError):
        loader.load(value)


def test_traversal_rejected(loader, storyboard_file):
    candidate = storyboard_file.parent / ".." / storyboard_file.parent.name / storyboard_file.name

    with pytest.raises(UnsafePathError):
        loader.load(candidate)


def test_file_symlink_rejected(loader, storyboard_file):
    alias = storyboard_file.with_name("alias.json")

    alias.symlink_to(storyboard_file)

    with pytest.raises(UnsafePathError):
        loader.load(alias)


def test_parent_symlink_rejected(loader, storyboard_file, tmp_path):
    alias = tmp_path.parent / f"{tmp_path.name}-alias"

    alias.symlink_to(
        storyboard_file.parent,
        target_is_directory=True,
    )

    try:
        with pytest.raises(UnsafePathError):
            loader.load(alias / storyboard_file.name)

    finally:
        if os.name == "nt":
            alias.rmdir()
        else:
            alias.unlink()


@pytest.mark.skipif(
    os.name != "nt",
    reason="Windows junction test",
)
def test_parent_junction_rejected(loader, storyboard_file, tmp_path):
    alias = tmp_path.parent / f"{tmp_path.name}-junction"

    result = subprocess.run(
        [
            "cmd.exe",
            "/c",
            "mklink",
            "/J",
            str(alias),
            str(storyboard_file.parent),
        ],
        capture_output=True,
        timeout=15,
        check=False,
    )

    assert result.returncode == 0

    try:
        with pytest.raises(UnsafePathError):
            loader.load(alias / storyboard_file.name)

    finally:
        os.rmdir(alias)


def test_read_failure_wrapped(loader, storyboard_file, monkeypatch):
    original = Path.open

    def open_file(path, *args, **kwargs):
        if path == storyboard_file:
            raise PermissionError("Synthetic read denial.")

        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)

    with pytest.raises(
        StoryboardValidationError,
        match="Cannot read storyboard",
    ):
        loader.load(storyboard_file)


def test_deeply_nested_json_rejected(loader, storyboard_file):
    storyboard_file.write_bytes(b"[" * 2000 + b"0" + b"]" * 2000)

    with pytest.raises(StoryboardValidationError):
        loader.load(storyboard_file)
