"""Permanent tests for deterministic cache identities."""

import hashlib
import json
import os
from pathlib import Path
from threading import Event

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.errors import (
    CacheError,
    ProcessCancelledError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
    Storyboard,
)
from ai_film_studio.infrastructure.cache_keys import (
    MediaToolIdentity,
    build_cache_key,
    canonical_hash,
    hash_file,
    storyboard_hash,
)
from ai_film_studio.infrastructure.shot_renderer import (
    build_video_filter,
)


@pytest.fixture
def environment(tmp_path):

    root = tmp_path.resolve()

    image = root / "image.png"
    audio = root / "audio.wav"

    image.write_bytes(b"synthetic-image")
    audio.write_bytes(b"synthetic-audio")

    shot = Shot(
        shot_id="shot-001",
        image_path="assets/image.png",
        duration_frames=240,
        camera_motion="zoom_in",
    )

    tools = MediaToolIdentity(
        ffmpeg_version="ffmpeg version test",
        ffmpeg_sha256="a" * 64,
        ffprobe_version="ffprobe version test",
        ffprobe_sha256="b" * 64,
    )

    return {
        "root": root,
        "image": image,
        "audio": audio,
        "shot": shot,
        "tools": tools,
        "profile": OutputProfile(),
    }


def changed_shot(env, **updates):

    return Shot.model_validate(
        {
            **env["shot"].model_dump(),
            **updates,
        }
    )


def key(env, **updates):

    arguments = {
        "shot": env["shot"],
        "image_path": env["image"],
        "audio_path": None,
        "profile": env["profile"],
        "tools": env["tools"],
    }

    arguments.update(updates)

    return build_cache_key(**arguments)


def test_canonical_json_hash():

    payload = {"b": 2, "a": 1}

    expected = hashlib.sha256(b'{"a":1,"b":2}').hexdigest()

    assert canonical_hash(payload) == expected


def test_json_key_order_independence():

    assert canonical_hash({"a": 1, "b": 2}) == canonical_hash({"b": 2, "a": 1})


def test_nested_key_order_independence():

    assert canonical_hash(
        {
            "nested": {"x": 1, "y": 2},
        }
    ) == canonical_hash(
        {
            "nested": {"y": 2, "x": 1},
        }
    )


def test_array_order_is_significant():

    assert canonical_hash({"items": [1, 2]}) != canonical_hash({"items": [2, 1]})


def test_utf8_serialization():

    payload = {"title": "\u00f6\u015f"}

    expected = hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    assert canonical_hash(payload) == expected


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        object(),
        b"bytes",
        {1, 2},
    ],
)
def test_invalid_canonical_payload(value):

    with pytest.raises(CacheError):
        canonical_hash({"value": value})


def test_repeatable_cache_key(environment):

    env = environment

    first = key(env)

    assert len(first) == 64
    assert first == first.lower()
    assert int(first, 16) >= 0
    assert key(env) == first


def test_shot_identifier_independence(environment):

    env = environment

    assert key(
        env,
        shot=changed_shot(env, shot_id="different-shot"),
    ) == key(env)


def test_declared_image_path_independence(environment):

    env = environment

    assert key(
        env,
        shot=changed_shot(env, image_path="assets/other.png"),
    ) == key(env)


def test_filename_independence(environment):

    env = environment

    renamed = env["root"] / "renamed.png"

    renamed.write_bytes(env["image"].read_bytes())

    assert key(env, image_path=renamed) == key(env)


def test_timestamp_independence(environment):

    env = environment

    baseline = key(env)

    os.utime(
        env["image"],
        (1700000000, 1700000000),
    )

    assert key(env) == baseline


def test_image_content_invalidation(environment):

    env = environment

    baseline = key(env)

    env["image"].write_bytes(b"changed-image-content")

    assert key(env) != baseline


def test_image_input_format_invalidation(environment):

    env = environment

    jpeg = env["root"] / "image.jpg"

    jpeg.write_bytes(env["image"].read_bytes())

    assert key(env, image_path=jpeg) != key(env)


def test_jpeg_extension_equivalence(environment):

    env = environment

    paths = [
        env["root"] / "first.jpg",
        env["root"] / "second.jpeg",
    ]

    for path in paths:
        path.write_bytes(b"same-image-content")

    assert key(env, image_path=paths[0]) == key(env, image_path=paths[1])


@pytest.mark.parametrize(
    "frames",
    [1, 2, 13, 239, 241, 1440, 14400],
)
def test_frame_count_invalidation(environment, frames):

    env = environment

    assert key(
        env,
        shot=changed_shot(env, duration_frames=frames),
    ) != key(env)


def test_all_motion_keys_are_distinct(environment):

    env = environment

    keys = {
        key(
            env,
            shot=changed_shot(env, camera_motion=motion),
        )
        for motion in CameraMotion
    }

    assert len(keys) == len(CameraMotion)


@pytest.mark.parametrize(
    "motion",
    list(CameraMotion),
)
def test_single_frame_filter_fallback(environment, motion):

    env = environment

    shot = changed_shot(
        env,
        duration_frames=1,
        camera_motion=motion,
    )

    reference = changed_shot(
        env,
        duration_frames=1,
        camera_motion=CameraMotion.STATIC,
    )

    assert build_video_filter(shot, env["profile"]) == build_video_filter(reference, env["profile"])


@pytest.mark.parametrize(
    "profile",
    [
        OutputProfile(crf=18),
        OutputProfile(crf=23),
        OutputProfile(preset="slow"),
        OutputProfile(preset="ultrafast"),
    ],
)
def test_profile_invalidation(environment, profile):

    assert key(environment, profile=profile) != key(environment)


def test_effective_filter_invalidation(environment, monkeypatch):

    env = environment

    baseline = key(env)

    monkeypatch.setattr(
        "ai_film_studio.infrastructure.cache_keys.build_video_filter",
        lambda shot, profile: "modified-filter",
    )

    assert key(env) != baseline


def test_renderer_revision_invalidation(environment):

    assert key(
        environment,
        renderer_version="intermediate-renderer-2",
    ) != key(environment)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ffmpeg_version", "ffmpeg version newer"),
        ("ffmpeg_sha256", "c" * 64),
        ("ffprobe_version", "ffprobe version newer"),
        ("ffprobe_sha256", "d" * 64),
    ],
)
def test_media_tool_invalidation(environment, field, value):

    env = environment

    tools = MediaToolIdentity.model_validate(
        {
            **env["tools"].model_dump(),
            field: value,
        }
    )

    assert key(env, tools=tools) != key(env)


def test_silence_and_explicit_audio_are_distinct(environment):

    env = environment

    baseline = key(env)

    shot = changed_shot(env, audio_path="assets/audio.wav")

    assert (
        key(
            env,
            shot=shot,
            audio_path=env["audio"],
        )
        != baseline
    )


def test_audio_content_invalidation(environment):

    env = environment

    shot = changed_shot(env, audio_path="assets/audio.wav")

    baseline = key(
        env,
        shot=shot,
        audio_path=env["audio"],
    )

    env["audio"].write_bytes(b"changed-audio-content")

    assert (
        key(
            env,
            shot=shot,
            audio_path=env["audio"],
        )
        != baseline
    )


def test_audio_filename_independence(environment):

    env = environment

    renamed = env["root"] / "renamed.wav"

    renamed.write_bytes(env["audio"].read_bytes())

    first = changed_shot(env, audio_path="assets/audio.wav")

    second = changed_shot(env, audio_path="assets/renamed.wav")

    assert key(
        env,
        shot=first,
        audio_path=env["audio"],
    ) == key(
        env,
        shot=second,
        audio_path=renamed,
    )


def test_missing_audio_rejected(environment):

    env = environment

    with pytest.raises(CacheError):
        key(
            env,
            shot=changed_shot(env, audio_path="assets/audio.wav"),
        )


def test_unexpected_audio_rejected(environment):

    with pytest.raises(CacheError):
        key(
            environment,
            audio_path=environment["audio"],
        )


@pytest.mark.parametrize(
    "extension",
    [".gif", ".webp", ".bmp", ".txt", ""],
)
def test_unsupported_image_format(environment, extension):

    env = environment

    path = env["root"] / ("image" + extension)
    path.write_bytes(b"synthetic-image")

    with pytest.raises(CacheError):
        key(env, image_path=path)


def test_unsupported_audio_format(environment):

    env = environment

    path = env["root"] / "audio.mp3"
    path.write_bytes(b"synthetic-audio")

    with pytest.raises(CacheError):
        key(
            env,
            shot=changed_shot(env, audio_path="assets/audio.mp3"),
            audio_path=path,
        )


@pytest.mark.parametrize(
    "version",
    ["", " ", None, 1, True],
)
def test_invalid_renderer_revision(environment, version):

    with pytest.raises(CacheError):
        key(
            environment,
            renderer_version=version,
        )


@pytest.mark.parametrize(
    "field",
    ["shot", "profile", "tools", "image_path"],
)
def test_invalid_model_inputs(environment, field):

    with pytest.raises(CacheError):
        key(
            environment,
            **{field: None},
        )


def test_invalid_shot_instance_revalidated(environment):

    env = environment

    invalid = env["shot"].model_copy(update={"duration_frames": 0})

    with pytest.raises(ValidationError):
        key(env, shot=invalid)


def test_invalid_profile_instance_revalidated(environment):

    env = environment

    invalid = env["profile"].model_copy(update={"crf": 100})

    with pytest.raises(ValidationError):
        key(env, profile=invalid)


def test_invalid_tool_instance_revalidated(environment):

    env = environment

    invalid = env["tools"].model_copy(update={"ffmpeg_sha256": "invalid"})

    with pytest.raises(ValidationError):
        key(env, tools=invalid)


@pytest.mark.parametrize(
    "field",
    ["ffmpeg_version", "ffprobe_version"],
)
@pytest.mark.parametrize(
    "value",
    ["", " ", None, 1],
)
def test_invalid_tool_versions(environment, field, value):

    data = environment["tools"].model_dump()
    data[field] = value

    with pytest.raises(ValidationError):
        MediaToolIdentity.model_validate(data)


@pytest.mark.parametrize(
    "field",
    ["ffmpeg_sha256", "ffprobe_sha256"],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        "a" * 63,
        "a" * 65,
        "A" * 64,
        "g" * 64,
        None,
    ],
)
def test_invalid_tool_digests(environment, field, value):

    data = environment["tools"].model_dump()
    data[field] = value

    with pytest.raises(ValidationError):
        MediaToolIdentity.model_validate(data)


def test_tool_identity_immutable(environment):

    with pytest.raises(ValidationError):
        environment["tools"].ffmpeg_version = "changed"


def test_tool_identity_json_round_trip(environment):

    tools = environment["tools"]

    assert MediaToolIdentity.model_validate_json(tools.model_dump_json()) == tools


def test_streaming_file_hash(environment):

    path = environment["root"] / "large.bin"

    data = b"streaming-test" * 250000
    path.write_bytes(data)

    assert hash_file(path) == hashlib.sha256(data).hexdigest()


def test_empty_file_hash(environment):

    path = environment["root"] / "empty.bin"

    path.touch()

    assert hash_file(path) == hashlib.sha256(b"").hexdigest()


def test_missing_file_rejected(environment):

    with pytest.raises(CacheError):
        hash_file(environment["root"] / "missing.bin")


def test_directory_rejected(environment):

    with pytest.raises(CacheError):
        hash_file(environment["root"])


def test_relative_path_rejected():

    with pytest.raises(CacheError):
        hash_file(Path("relative.bin"))


def test_traversal_path_rejected(environment):

    path = environment["root"] / ".." / "file.bin"

    with pytest.raises(CacheError):
        hash_file(path)


def test_pre_cancelled_hash(environment):

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        hash_file(
            environment["image"],
            cancel_event=event,
        )


def test_pre_cancelled_cache_key(environment):

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        key(
            environment,
            cancel_event=event,
        )


def storyboard(env):

    return Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-001",
        title="Pilot",
        shots=(
            env["shot"],
            changed_shot(env, shot_id="shot-002"),
        ),
    )


def test_storyboard_json_round_trip(environment):

    original = storyboard(environment)

    restored = Storyboard.model_validate_json(original.model_dump_json())

    assert storyboard_hash(restored) == storyboard_hash(original)


def test_storyboard_title_invalidation(environment):

    original = storyboard(environment)

    edited = Storyboard.model_validate(
        {
            **original.model_dump(),
            "title": "Edited title",
        }
    )

    assert storyboard_hash(edited) != storyboard_hash(original)


def test_storyboard_order_invalidation(environment):

    original = storyboard(environment)

    edited = Storyboard.model_validate(
        {
            **original.model_dump(),
            "shots": tuple(reversed(original.shots)),
        }
    )

    assert storyboard_hash(edited) != storyboard_hash(original)


def test_storyboard_id_invalidation(environment):

    original = storyboard(environment)

    edited = Storyboard.model_validate(
        {
            **original.model_dump(),
            "storyboard_id": "pilot-002",
        }
    )

    assert storyboard_hash(edited) != storyboard_hash(original)


def test_storyboard_invalid_type_rejected():

    with pytest.raises(CacheError):
        storyboard_hash({})


def test_storyboard_asset_content_is_separate(environment):

    env = environment

    original = storyboard(env)

    identity = storyboard_hash(original)
    cache_key = key(env)

    env["image"].write_bytes(b"modified")

    assert storyboard_hash(original) == identity
    assert key(env) != cache_key
