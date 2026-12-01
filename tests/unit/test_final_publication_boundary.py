"""Regression tests for final publication commit semantics."""

import logging
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.infrastructure import final_media_composer
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)
from ai_film_studio.infrastructure.final_media_composer import (
    FFmpegFinalMediaComposer,
)


@pytest.fixture
def env(tmp_path, monkeypatch):
    root = tmp_path.resolve()

    video = root / "video.mp4"
    audio = root / "audio.mp4"
    output = root / "film.mp4"

    video.write_bytes(b"synthetic-video")
    audio.write_bytes(b"synthetic-audio")

    publisher = AtomicOutputPublisher()
    verifier = Mock()

    composer = FFmpegFinalMediaComposer(
        root / "ffmpeg.exe",
        Mock(),
        verifier,
        publisher,
    )

    def remux(video, audio, destination, cancel_event):
        destination.write_bytes(b"synthetic-verified-final")

    monkeypatch.setattr(
        composer,
        "_remux",
        remux,
    )

    return {
        "root": root,
        "video": video,
        "audio": audio,
        "output": output,
        "composer": composer,
        "publisher": publisher,
        "verifier": verifier,
    }


def compose(env, **updates):
    parameters = {
        "expected_frames": 24,
        "profile": OutputProfile(),
    }

    parameters.update(updates)

    return env["composer"].compose(
        env["video"],
        env["audio"],
        env["output"],
        **parameters,
    )


def inject_cleanup_failure(monkeypatch):
    class FailingCleanup:
        def __init__(self, *args, **kwargs):
            self.workspace = TemporaryDirectory(*args, **kwargs)

        def __enter__(self):
            return self.workspace.__enter__()

        def __exit__(self, exc_type, exc, traceback):
            self.workspace.__exit__(exc_type, exc, traceback)

            raise OSError("Synthetic workspace cleanup failure.")

    monkeypatch.setattr(
        final_media_composer,
        "TemporaryDirectory",
        FailingCleanup,
    )


@pytest.mark.parametrize(
    "overwrite",
    [False, True],
)
def test_postcommit_cleanup_failure_returns_output(env, monkeypatch, caplog, overwrite):
    if overwrite:
        env["output"].write_bytes(b"previous-valid-output")

    inject_cleanup_failure(monkeypatch)

    with caplog.at_level(logging.WARNING):
        result = compose(
            env,
            overwrite=overwrite,
        )

    assert result == env["output"]

    assert result.read_bytes() == (b"synthetic-verified-final")

    assert "workspace cleanup failed" in caplog.text

    env["verifier"].verify.assert_called_once()


@pytest.mark.parametrize(
    "existing",
    [False, True],
)
def test_precommit_filesystem_failure_remains_failure(env, existing):
    if existing:
        env["output"].write_bytes(b"previous-valid-output")

    env["verifier"].verify.side_effect = OSError("Synthetic verification filesystem failure.")

    with pytest.raises(
        RenderError,
        match="Final media filesystem failure",
    ):
        compose(env, overwrite=existing)

    if existing:
        assert env["output"].read_bytes() == (b"previous-valid-output")
    else:
        assert not env["output"].exists()


def test_precommit_cleanup_failure_does_not_publish(env, monkeypatch):
    env["output"].write_bytes(b"previous-valid-output")

    inject_cleanup_failure(monkeypatch)

    env["verifier"].verify.side_effect = OSError("Synthetic precommit failure.")

    with pytest.raises(RenderError):
        compose(env, overwrite=True)

    assert env["output"].read_bytes() == (b"previous-valid-output")


def test_cancellation_after_publication_returns_output(env, monkeypatch):
    event = Event()

    original = env["publisher"].publish

    def publish(*args, **kwargs):
        result = original(*args, **kwargs)

        event.set()

        return result

    monkeypatch.setattr(
        env["publisher"],
        "publish",
        publish,
    )

    result = compose(
        env,
        cancel_event=event,
    )

    assert event.is_set()
    assert result == env["output"]
    assert result.is_file()


def test_cancellation_before_publication_preserves_output(
    env,
):
    event = Event()

    env["output"].write_bytes(b"previous-valid-output")

    def verify(*args, **kwargs):
        event.set()

    env["verifier"].verify.side_effect = verify

    with pytest.raises(ProcessCancelledError):
        compose(
            env,
            overwrite=True,
            cancel_event=event,
        )

    assert env["output"].read_bytes() == (b"previous-valid-output")


def test_source_files_remain_unchanged(env, monkeypatch):
    inject_cleanup_failure(monkeypatch)

    video_before = env["video"].read_bytes()
    audio_before = env["audio"].read_bytes()

    compose(env)

    assert env["video"].read_bytes() == video_before
    assert env["audio"].read_bytes() == audio_before
