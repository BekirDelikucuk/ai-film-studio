"""Permanent tests for local artifact cache storage."""

import hashlib
import json
import os
from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.cache_artifact import (
    CachedArtifactMetadata,
)
from ai_film_studio.domain.errors import (
    CacheError,
    MediaValidationError,
    ProcessCancelledError,
    ProcessTimeoutError,
    UnsafePathError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure.artifact_cache import (
    LocalArtifactCache,
)


@pytest.fixture
def environment(tmp_path):

    root = tmp_path.resolve()

    cache_root = root / "cache"

    source = root / "source.mkv"

    source.write_bytes(b"synthetic-artifact" * 100)

    validator = Mock()

    cache = LocalArtifactCache(
        cache_root,
        validator,
    )

    return {
        "root": cache_root,
        "source": source,
        "cache": cache,
        "validator": validator,
        "key": "a" * 64,
        "parameters": {
            "shot_id": "shot-001",
            "expected_frames": 120,
            "profile": OutputProfile(),
            "renderer_version": "intermediate-renderer-1",
            "ffmpeg_version": "ffmpeg version test",
        },
    }


def store(env, **updates):

    return env["cache"].store(
        env["source"],
        env["key"],
        **{
            **env["parameters"],
            **updates,
        },
    )


def lookup(env, **updates):

    return env["cache"].lookup(
        env["key"],
        **{
            **env["parameters"],
            **updates,
        },
    )


def entry_path(env):

    return env["root"] / "artifacts" / env["key"][:2] / env["key"]


def quarantine_entries(env):

    return list((env["root"] / "quarantine").iterdir())


def assert_no_staging(env):

    assert not list(env["root"].rglob(".cache-stage-*"))


def test_cache_directories_created(environment):

    root = environment["root"]

    assert (root / "artifacts").is_dir()
    assert (root / "quarantine").is_dir()


def test_initial_lookup_is_miss(environment):

    assert lookup(environment) is None

    environment["validator"].validate_cached.assert_not_called()


def test_lookup_does_not_create_shard(environment):

    assert lookup(environment) is None

    assert not entry_path(environment).parent.exists()


def test_store_publishes_artifact(environment):

    env = environment

    artifact = store(env)

    path = Path(artifact.file_path)

    assert path == entry_path(env) / "artifact.mkv"

    assert path.read_bytes() == env["source"].read_bytes()

    assert artifact.file_hash == hashlib.sha256(path.read_bytes()).hexdigest()

    assert artifact.file_size_bytes == path.stat().st_size

    assert artifact.frame_count == 120

    assert artifact.shot_id == "shot-001"

    assert_no_staging(env)


def test_store_publishes_valid_metadata(environment):

    env = environment

    artifact = store(env)

    metadata = CachedArtifactMetadata.model_validate_json(
        (entry_path(env) / "metadata.json").read_text(encoding="utf-8")
    )

    assert metadata.file_hash == artifact.file_hash

    assert metadata.cache_key == env["key"]

    assert metadata.frame_count == artifact.frame_count

    assert metadata.created_at == artifact.created_at

    assert "shot_id" not in metadata.model_dump()


def test_store_verifies_before_publication(environment):

    env = environment

    def verify(path, **kwargs):

        assert path.is_file()

        assert not entry_path(env).exists()

        assert kwargs["expected_frames"] == 120

        assert kwargs["profile"] == OutputProfile()

    env["validator"].validate_cached.side_effect = verify

    store(env)

    assert entry_path(env).is_dir()


def test_verified_lookup(environment):

    env = environment

    original = store(env)

    env["validator"].reset_mock()

    assert lookup(env) == original

    env["validator"].validate_cached.assert_called_once()


def test_cross_shot_reuse(environment):

    env = environment

    first = store(env)

    second = lookup(
        env,
        shot_id="another-shot",
    )

    assert second is not None

    assert second.shot_id == "another-shot"

    assert second.file_path == first.file_path

    assert second.file_hash == first.file_hash

    assert second.created_at == first.created_at


def test_persistent_reopen(environment):

    env = environment

    original = store(env)

    env["cache"] = LocalArtifactCache(
        env["root"],
        env["validator"],
    )

    assert lookup(env) == original


def test_existing_valid_entry_preserved(environment):

    env = environment

    first = store(env)

    metadata_path = entry_path(env) / "metadata.json"

    before = metadata_path.read_bytes()

    env["source"].write_bytes(b"different-source")

    second = store(env)

    assert second == first

    assert metadata_path.read_bytes() == before

    assert Path(first.file_path).read_bytes() != (env["source"].read_bytes())


@pytest.mark.parametrize(
    "value",
    [
        "",
        "../escape",
        "a" * 63,
        "A" * 64,
        None,
        True,
    ],
)
def test_invalid_cache_key(environment, value):

    environment["key"] = value

    with pytest.raises(CacheError):
        lookup(environment)


@pytest.mark.parametrize(
    "value",
    [0, -1, True, 1.0, "120", None, 1000000000],
)
def test_invalid_frame_budget(environment, value):

    with pytest.raises(CacheError):
        lookup(
            environment,
            expected_frames=value,
        )


@pytest.mark.parametrize(
    "field",
    [
        "shot_id",
        "renderer_version",
        "ffmpeg_version",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", None, 1],
)
def test_invalid_request_identity(environment, field, value):

    with pytest.raises(CacheError):
        lookup(
            environment,
            **{field: value},
        )


def test_invalid_profile(environment):

    with pytest.raises(CacheError):
        lookup(
            environment,
            profile=None,
        )


def test_missing_source_rejected(environment):

    env = environment

    env["source"].unlink()

    with pytest.raises(CacheError):
        store(env)

    assert not entry_path(env).exists()

    assert_no_staging(env)


def test_empty_source_rejected(environment):

    env = environment

    env["source"].write_bytes(b"")

    with pytest.raises(CacheError):
        store(env)

    assert not entry_path(env).exists()


def test_unsupported_source_extension(environment):

    env = environment

    env["source"] = env["source"].with_suffix(".mp4")

    with pytest.raises(CacheError):
        store(env)


def test_relative_source_rejected(environment):

    env = environment

    env["source"] = Path("relative.mkv")

    with pytest.raises(UnsafePathError):
        store(env)


def test_missing_metadata_quarantined(environment):

    env = environment

    store(env)

    (entry_path(env) / "metadata.json").unlink()

    assert lookup(env) is None

    assert len(quarantine_entries(env)) == 1

    assert not entry_path(env).exists()


def test_missing_artifact_quarantined(environment):

    env = environment

    store(env)

    (entry_path(env) / "artifact.mkv").unlink()

    assert lookup(env) is None

    assert len(quarantine_entries(env)) == 1


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"not-json",
        b"[]",
        b"null",
        b"\xff\xfe",
        b'{"frame_count": NaN}',
        b'{"cache_key":"a","cache_key":"b"}',
        b"x" * (64 * 1024 + 1),
    ],
)
def test_invalid_metadata_quarantined(environment, payload):

    env = environment

    store(env)

    (entry_path(env) / "metadata.json").write_bytes(payload)

    assert lookup(env) is None

    assert len(quarantine_entries(env)) == 1

    assert not entry_path(env).exists()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cache_key", "b" * 64),
        ("file_hash", "b" * 64),
        ("frame_count", 121),
        ("file_size_bytes", 1),
        ("renderer_version", "different-renderer"),
        ("ffmpeg_version", "different-ffmpeg"),
        ("schema_version", "2.0"),
        ("shot_id", "unexpected"),
    ],
)
def test_metadata_mismatch_quarantined(environment, field, value):

    env = environment

    store(env)

    path = entry_path(env) / "metadata.json"

    payload = json.loads(path.read_text(encoding="utf-8"))

    payload[field] = value

    path.write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    assert lookup(env) is None

    assert len(quarantine_entries(env)) == 1


def test_same_size_corruption_detected(environment):

    env = environment

    original = store(env)

    path = Path(original.file_path)

    content = path.read_bytes()

    corrupted = bytes([content[0] ^ 255]) + content[1:]

    path.write_bytes(corrupted)

    assert len(corrupted) == len(content)

    assert lookup(env) is None

    quarantined = quarantine_entries(env)

    assert len(quarantined) == 1

    assert (quarantined[0] / "artifact.mkv").read_bytes() == corrupted


def test_truncated_artifact_quarantined(environment):

    env = environment

    original = store(env)

    path = Path(original.file_path)

    path.write_bytes(b"truncated")

    assert lookup(env) is None

    assert len(quarantine_entries(env)) == 1


def test_recreate_after_corruption(environment):

    env = environment

    first = store(env)

    Path(first.file_path).write_bytes(b"corrupted")

    assert lookup(env) is None

    repaired = store(env)

    assert repaired.file_hash == first.file_hash

    assert repaired.file_path == first.file_path

    assert lookup(env) == repaired

    assert len(quarantine_entries(env)) == 1


@pytest.mark.parametrize(
    "exception",
    [
        MediaValidationError,
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_lookup_validation_failure_preserves_entry(environment, exception):

    env = environment

    original = store(env)

    env["validator"].validate_cached.side_effect = exception("Synthetic validation failure.")

    with pytest.raises(exception):
        lookup(env)

    assert Path(original.file_path).is_file()

    assert quarantine_entries(env) == []


@pytest.mark.parametrize(
    "exception",
    [
        MediaValidationError,
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_failed_store_cleans_staging(environment, exception):

    env = environment

    env["validator"].validate_cached.side_effect = exception("Synthetic validation failure.")

    with pytest.raises(exception):
        store(env)

    assert not entry_path(env).exists()

    assert quarantine_entries(env) == []

    assert_no_staging(env)


def test_pre_cancelled_lookup(environment):

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        lookup(
            environment,
            cancel_event=event,
        )


def test_pre_cancelled_store(environment):

    env = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        store(
            env,
            cancel_event=event,
        )

    assert not entry_path(env).exists()


def test_cancellation_during_store_validation(environment):

    env = environment

    event = Event()

    def verify(path, **kwargs):

        event.set()

    env["validator"].validate_cached.side_effect = verify

    with pytest.raises(ProcessCancelledError):
        store(
            env,
            cancel_event=event,
        )

    assert not entry_path(env).exists()

    assert_no_staging(env)


def test_lookup_detects_media_change_during_validation(environment):

    env = environment

    store(env)

    def verify(path, **kwargs):

        path.write_bytes(b"changed")

    env["validator"].validate_cached.side_effect = verify

    with pytest.raises(CacheError):
        lookup(env)

    assert quarantine_entries(env) == []


def test_store_detects_staged_media_change(environment):

    env = environment

    original = env["source"].read_bytes()

    def verify(path, **kwargs):

        path.write_bytes(b"changed")

    env["validator"].validate_cached.side_effect = verify

    with pytest.raises(CacheError):
        store(env)

    assert not entry_path(env).exists()

    assert env["source"].read_bytes() == original

    assert_no_staging(env)


def test_failed_publication_cleans_staging(environment, monkeypatch):

    env = environment

    def fail(*args, **kwargs):

        raise OSError("Synthetic rename failure.")

    monkeypatch.setattr(os, "rename", fail)

    with pytest.raises(CacheError):
        store(env)

    assert not entry_path(env).exists()

    assert_no_staging(env)


def test_failed_quarantine_is_not_hit(environment, monkeypatch):

    env = environment

    original = store(env)

    Path(original.file_path).write_bytes(b"corrupted")

    def fail(*args, **kwargs):

        raise OSError("Synthetic quarantine failure.")

    monkeypatch.setattr(os, "rename", fail)

    with pytest.raises(CacheError):
        lookup(env)

    assert entry_path(env).exists()


def test_artifact_source_remains_unchanged(environment):

    env = environment

    before = env["source"].read_bytes()

    store(env)

    lookup(env)

    assert env["source"].read_bytes() == before
