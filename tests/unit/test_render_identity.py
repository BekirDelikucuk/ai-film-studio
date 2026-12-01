"""Permanent tests for orchestration content identities."""

from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.validator import ValidatedShot
from ai_film_studio.domain.errors import (
    DependencyError,
    ProcessCancelledError,
    ProcessTimeoutError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
    Storyboard,
)
from ai_film_studio.infrastructure import render_identity
from ai_film_studio.infrastructure.cache_keys import (
    RENDERER_VERSION,
    MediaToolIdentity,
    build_cache_key,
    storyboard_hash,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegExecutables
from ai_film_studio.infrastructure.render_identity import (
    LocalRenderIdentityFactory,
)


@pytest.fixture
def env(tmp_path, monkeypatch):
    root = tmp_path.resolve()

    tools = FFmpegExecutables(
        ffmpeg=root / "ffmpeg.exe",
        ffprobe=root / "ffprobe.exe",
    )

    tool_identity = MediaToolIdentity(
        ffmpeg_version="ffmpeg version test",
        ffmpeg_sha256="a" * 64,
        ffprobe_version="ffprobe version test",
        ffprobe_sha256="b" * 64,
    )

    runner = Mock()

    inspect = Mock(return_value=tool_identity)

    monkeypatch.setattr(
        render_identity,
        "inspect_tool_identity",
        inspect,
    )

    factory = LocalRenderIdentityFactory(tools, runner)

    identity = factory.create()

    image = root / "source.png"
    image.write_bytes(b"synthetic-image")

    shot = Shot(
        shot_id="shot-001",
        image_path="assets/source.png",
        duration_frames=240,
    )

    validated = ValidatedShot(
        shot=shot,
        image_path=image,
        audio_path=None,
    )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-001",
        title="Identity Test",
        shots=(shot,),
    )

    return {
        "tools": tools,
        "tool_identity": tool_identity,
        "runner": runner,
        "inspect": inspect,
        "factory": factory,
        "identity": identity,
        "shot": validated,
        "storyboard": storyboard,
        "profile": OutputProfile(),
    }


def key(env, **kwargs):
    return env["identity"].shot_key(
        env["shot"],
        profile=env["profile"],
        **kwargs,
    )


def test_factory_inspects_tool_identity(env):
    env["inspect"].assert_called_once_with(
        env["tools"],
        env["runner"],
        cancel_event=None,
    )


def test_renderer_version(env):
    assert env["identity"].renderer_version == RENDERER_VERSION


def test_ffmpeg_version(env):
    assert env["identity"].ffmpeg_version == (env["tool_identity"].ffmpeg_version)


def test_storyboard_digest_matches_existing_algorithm(env):
    assert env["identity"].storyboard_digest(env["storyboard"]) == storyboard_hash(
        env["storyboard"]
    )


def test_shot_key_matches_existing_algorithm(env):
    shot = env["shot"]

    expected = build_cache_key(
        shot.shot,
        shot.image_path,
        shot.audio_path,
        profile=env["profile"],
        tools=env["tool_identity"],
    )

    assert key(env) == expected


def test_repeated_key_is_deterministic(env):
    assert key(env) == key(env)


def test_changed_source_changes_key(env):
    before = key(env)

    env["shot"].image_path.write_bytes(b"changed-source")

    assert key(env) != before


def test_changed_profile_changes_key(env):
    before = key(env)

    env["profile"] = OutputProfile(crf=18)

    assert key(env) != before


def test_key_calculation_does_not_reinspect_tools(env):
    key(env)
    key(env)

    assert env["inspect"].call_count == 1


def test_unchanged_tools_verified(env):
    env["identity"].verify_tools()

    assert env["inspect"].call_count == 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ffmpeg_version", "ffmpeg version changed"),
        ("ffprobe_version", "ffprobe version changed"),
        ("ffmpeg_sha256", "c" * 64),
        ("ffprobe_sha256", "d" * 64),
    ],
)
def test_changed_tool_identity_rejected(env, field, value):
    env["inspect"].return_value = env["tool_identity"].model_copy(update={field: value})

    with pytest.raises(DependencyError):
        env["identity"].verify_tools()


def test_factory_forwards_cancellation_event(env):
    event = Event()

    env["factory"].create(cancel_event=event)

    env["inspect"].assert_called_with(
        env["tools"],
        env["runner"],
        cancel_event=event,
    )


def test_tool_verification_forwards_event(env):
    event = Event()

    env["identity"].verify_tools(cancel_event=event)

    env["inspect"].assert_called_with(
        env["tools"],
        env["runner"],
        cancel_event=event,
    )


def test_cancelled_key_calculation(env):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        key(env, cancel_event=event)


@pytest.mark.parametrize(
    "exception",
    [
        DependencyError,
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_factory_preserves_inspection_errors(env, exception):
    env["inspect"].side_effect = exception("Synthetic inspection failure.")

    with pytest.raises(exception):
        env["factory"].create()


@pytest.mark.parametrize(
    "exception",
    [
        DependencyError,
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_verification_preserves_inspection_errors(env, exception):
    env["inspect"].side_effect = exception("Synthetic verification failure.")

    with pytest.raises(exception):
        env["identity"].verify_tools()
