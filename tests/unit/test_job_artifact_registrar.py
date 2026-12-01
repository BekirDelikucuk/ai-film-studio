"""Tests for persistent job-owned artifact registration."""

from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    MediaValidationError,
    ProcessCancelledError,
    ProcessTimeoutError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.domain.render_job import canonical_duration
from ai_film_studio.infrastructure.cache_keys import hash_file
from ai_film_studio.infrastructure.job_artifact_registrar import (
    LocalJobArtifactRegistrar,
)


@pytest.fixture
def env(tmp_path):
    root = tmp_path.resolve()

    artifact = root / "shot-000001.mkv"

    artifact.write_bytes(b"synthetic-persistent-media")

    validator = Mock()

    registrar = LocalJobArtifactRegistrar(validator)

    return {
        "path": artifact,
        "validator": validator,
        "registrar": registrar,
        "parameters": {
            "shot_id": "shot-001",
            "cache_key": "a" * 64,
            "expected_frames": 240,
            "profile": OutputProfile(),
            "renderer_version": "intermediate-renderer-1",
            "ffmpeg_version": "ffmpeg version test",
        },
    }


def register(env, **updates):
    parameters = {
        **env["parameters"],
        **updates,
    }

    return env["registrar"].register(
        env["path"],
        **parameters,
    )


def test_register_verified_artifact(env):
    result = register(env)

    assert result.shot_id == "shot-001"
    assert result.cache_key == "a" * 64
    assert result.file_path == str(env["path"])
    assert result.file_hash == hash_file(env["path"])
    assert result.frame_count == 240
    assert result.duration_seconds == canonical_duration(240)
    assert result.file_size_bytes == env["path"].stat().st_size

    assert result.renderer_version == ("intermediate-renderer-1")

    assert result.ffmpeg_version == ("ffmpeg version test")


def test_media_validator_contract(env):
    event = Event()

    register(
        env,
        cancel_event=event,
    )

    env["validator"].validate_cached.assert_called_once_with(
        env["path"],
        expected_frames=240,
        profile=env["parameters"]["profile"],
        cancel_event=event,
    )


def test_registration_does_not_modify_media(env):
    before = env["path"].read_bytes()

    register(env)

    assert env["path"].read_bytes() == before


@pytest.mark.parametrize(
    "path",
    [
        None,
        "relative.mkv",
        Path("relative.mkv"),
    ],
)
def test_invalid_path_rejected(env, path):
    env["path"] = path

    with pytest.raises(RenderError):
        register(env)

    env["validator"].validate_cached.assert_not_called()


def test_non_mkv_extension_rejected(env):
    env["path"] = env["path"].with_suffix(".mp4")

    with pytest.raises(RenderError):
        register(env)


@pytest.mark.parametrize(
    "frames",
    [0, -1, True, False, 240.0, "240", None],
)
def test_invalid_frame_count_rejected(env, frames):
    with pytest.raises(RenderError):
        register(
            env,
            expected_frames=frames,
        )

    env["validator"].validate_cached.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shot_id", ""),
        ("shot_id", " "),
        ("cache_key", "invalid"),
        ("cache_key", "A" * 64),
        ("renderer_version", ""),
        ("ffmpeg_version", " "),
    ],
)
def test_invalid_artifact_metadata(env, field, value):
    with pytest.raises(RenderError):
        register(
            env,
            **{field: value},
        )

    env["validator"].validate_cached.assert_not_called()


def test_empty_artifact_rejected(env):
    env["path"].write_bytes(b"")

    with pytest.raises(RenderError):
        register(env)

    env["validator"].validate_cached.assert_not_called()


@pytest.mark.parametrize(
    "exception",
    [
        MediaValidationError,
        ProcessTimeoutError,
        ProcessCancelledError,
    ],
)
def test_validator_errors_propagate(env, exception):
    error = exception("Synthetic validation failure.")

    env["validator"].validate_cached.side_effect = error

    with pytest.raises(exception) as caught:
        register(env)

    assert caught.value is error
    assert env["path"].is_file()


def test_pre_cancelled_registration(env):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        register(
            env,
            cancel_event=event,
        )

    env["validator"].validate_cached.assert_not_called()


def test_cancellation_during_validation(env):
    event = Event()

    def validate(*args, **kwargs):
        event.set()

    env["validator"].validate_cached.side_effect = validate

    with pytest.raises(ProcessCancelledError):
        register(
            env,
            cancel_event=event,
        )

    assert env["path"].is_file()


def test_content_change_during_validation_rejected(env):
    def validate(*args, **kwargs):
        env["path"].write_bytes(b"changed-artifact")

    env["validator"].validate_cached.side_effect = validate

    with pytest.raises(
        RenderError,
        match="changed during verification",
    ):
        register(env)


def test_timestamp_change_during_validation_rejected(env):
    import os

    def validate(*args, **kwargs):
        metadata = env["path"].stat()

        os.utime(
            env["path"],
            ns=(
                metadata.st_atime_ns,
                metadata.st_mtime_ns + 2_000_000_000,
            ),
        )

    env["validator"].validate_cached.side_effect = validate

    with pytest.raises(
        RenderError,
        match="identity changed",
    ):
        register(env)


def test_distinct_registrations_preserve_content_identity(env):
    first = register(env)
    second = register(env)

    assert first.file_hash == second.file_hash
    assert first.cache_key == second.cache_key
    assert first.frame_count == second.frame_count
    assert first.file_path == second.file_path
