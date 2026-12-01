"""Tests for current-identity cache recovery reconciliation."""

from datetime import UTC, datetime
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.application.recovery import RecoveryReconciler
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    CacheError,
    MediaValidationError,
    ProcessCancelledError,
    ProcessTimeoutError,
    RecoveryError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Shot,
    Storyboard,
)
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
    canonical_duration,
)

TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def env():
    shots = tuple(
        Shot(
            shot_id=f"shot-{number:03d}",
            image_path=f"assets/shot-{number:03d}.png",
            duration_frames=240,
        )
        for number in range(1, 5)
    )

    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-001",
        title="Recovery Test",
        shots=shots,
    )

    keys = {shot.shot_id: f"{index:064x}" for index, shot in enumerate(shots, 1)}

    artifacts = {
        shot.shot_id: RenderArtifact(
            shot_id=shot.shot_id,
            cache_key=keys[shot.shot_id],
            file_path=f".cache/{shot.shot_id}.mkv",
            file_hash="a" * 64,
            frame_count=240,
            duration_seconds=canonical_duration(240),
            file_size_bytes=1024,
            renderer_version="intermediate-renderer-1",
            ffmpeg_version="ffmpeg version test",
            created_at=TIME,
        )
        for shot in shots
    }

    previous = RenderJob(
        schema_version="1.0",
        job_id="job-001",
        storyboard_id=storyboard.storyboard_id,
        storyboard_hash="b" * 64,
        status=RenderStatus.FAILED,
        created_at=TIME,
        updated_at=TIME,
        output_path="output/pilot.mp4",
        error_message="Interrupted.",
        completed_shots=("shot-001", "shot-002"),
        artifacts=(
            artifacts["shot-001"],
            artifacts["shot-002"],
        ),
    )

    cache = Mock()

    cache.lookup.side_effect = lambda key, **kwargs: (
        artifacts[kwargs["shot_id"]] if kwargs["shot_id"] in {"shot-001", "shot-003"} else None
    )

    parameters = {
        "storyboard_hash": "c" * 64,
        "cache_keys": keys,
        "profile": OutputProfile(),
        "renderer_version": "intermediate-renderer-1",
        "ffmpeg_version": "ffmpeg version test",
        "previous_job": previous,
    }

    return {
        "storyboard": storyboard,
        "artifacts": artifacts,
        "keys": keys,
        "previous": previous,
        "cache": cache,
        "reconciler": RecoveryReconciler(cache),
        "parameters": parameters,
    }


def run(env, **updates):
    arguments = {
        "storyboard": env["storyboard"],
        **env["parameters"],
        **updates,
    }

    return env["reconciler"].reconcile(**arguments)


def test_mixed_recovery_partition(env):
    result = run(env)

    assert result.reusable_shot_ids == ("shot-001", "shot-003")

    assert result.pending_shot_ids == ("shot-002", "shot-004")

    assert result.reusable_frame_count == 480


def test_unrecorded_cache_artifact_recovered(env):
    result = run(env)

    assert "shot-003" not in env["previous"].completed_shots

    assert "shot-003" in result.reusable_shot_ids


def test_recorded_cache_miss_not_reused(env):
    result = run(env)

    assert "shot-002" in env["previous"].completed_shots

    assert "shot-002" in result.pending_shot_ids


def test_previous_job_unchanged(env):
    before = env["previous"].model_dump_json()

    run(env)

    assert env["previous"].model_dump_json() == before


def test_current_storyboard_hash_used(env):
    result = run(env)

    assert result.storyboard_hash == "c" * 64

    assert result.storyboard_hash != (env["previous"].storyboard_hash)


def test_cache_lookup_contract(env):
    result = run(env)

    calls = env["cache"].lookup.call_args_list

    assert len(calls) == 4

    for call, shot_id in zip(calls, result.shot_ids, strict=True):
        assert call.args == (env["keys"][shot_id],)

        assert call.kwargs == {
            "shot_id": shot_id,
            "expected_frames": 240,
            "profile": env["parameters"]["profile"],
            "renderer_version": "intermediate-renderer-1",
            "ffmpeg_version": "ffmpeg version test",
            "cancel_event": None,
        }


def test_no_previous_job_required(env):
    result = run(env, previous_job=None)

    assert result.previous_job_id is None
    assert result.reusable_shot_count == 2


def test_all_cache_misses(env):
    env["cache"].lookup.side_effect = None
    env["cache"].lookup.return_value = None

    result = run(env)

    assert result.reusable_shot_count == 0
    assert result.pending_shot_count == 4


def test_all_cache_hits(env):
    env["cache"].lookup.side_effect = lambda key, **kwargs: env["artifacts"][kwargs["shot_id"]]

    result = run(env)

    assert result.all_shots_reusable
    assert result.reusable_frame_count == 960


def test_current_storyboard_order_preserved(env):
    reversed_storyboard = env["storyboard"].model_copy(
        update={
            "shots": tuple(reversed(env["storyboard"].shots)),
        }
    )

    result = run(
        env,
        storyboard=reversed_storyboard,
    )

    assert result.reusable_shot_ids == ("shot-003", "shot-001")

    assert result.pending_shot_ids == ("shot-004", "shot-002")


def test_changed_cache_identity_used(env):
    keys = {
        **env["keys"],
        "shot-001": "f" * 64,
    }

    env["cache"].lookup.side_effect = None
    env["cache"].lookup.return_value = None

    result = run(env, cache_keys=keys)

    assert result.pending_shot_count == 4

    assert env["cache"].lookup.call_args_list[0].args == ("f" * 64,)


def test_removed_storyboard_shot_not_looked_up(env):
    storyboard = env["storyboard"].model_copy(update={"shots": env["storyboard"].shots[1:]})

    keys = {shot.shot_id: env["keys"][shot.shot_id] for shot in storyboard.shots}

    result = run(
        env,
        storyboard=storyboard,
        cache_keys=keys,
    )

    assert result.total_shot_count == 3
    assert "shot-001" not in result.shot_ids


def test_historical_artifact_path_not_used(env):
    previous = env["previous"]

    dangerous = previous.artifacts[0].model_copy(
        update={"file_path": "../../untrusted/never-open.mkv"}
    )

    previous = previous.model_copy(
        update={
            "artifacts": (
                dangerous,
                previous.artifacts[1],
            )
        }
    )

    result = run(env, previous_job=previous)

    assert result.reusable_artifacts[0].file_path == (env["artifacts"]["shot-001"].file_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("storyboard", None),
        ("profile", None),
        ("previous_job", {}),
        ("storyboard_hash", "invalid"),
        ("storyboard_hash", None),
        ("renderer_version", ""),
        ("renderer_version", " "),
        ("renderer_version", None),
        ("ffmpeg_version", ""),
        ("ffmpeg_version", " "),
        ("ffmpeg_version", 1),
        ("cache_keys", None),
        ("cache_keys", []),
        ("cache_keys", {}),
    ],
)
def test_invalid_recovery_arguments(env, field, value):
    with pytest.raises(RecoveryError):
        run(env, **{field: value})

    env["cache"].lookup.assert_not_called()


def test_invalid_storyboard_instance(env):
    invalid = env["storyboard"].model_copy(update={"shots": ()})

    with pytest.raises(RecoveryError):
        run(env, storyboard=invalid)


def test_invalid_profile_instance(env):
    invalid = OutputProfile().model_copy(update={"crf": 99})

    with pytest.raises(RecoveryError):
        run(env, profile=invalid)


def test_invalid_previous_job_instance(env):
    invalid = env["previous"].model_copy(update={"storyboard_hash": "invalid"})

    with pytest.raises(RecoveryError):
        run(env, previous_job=invalid)


def test_unrelated_previous_storyboard_rejected(env):
    previous = env["previous"].model_copy(update={"storyboard_id": "unrelated"})

    with pytest.raises(RecoveryError):
        run(env, previous_job=previous)

    env["cache"].lookup.assert_not_called()


def test_missing_key_rejected(env):
    keys = dict(env["keys"])
    del keys["shot-004"]

    with pytest.raises(RecoveryError):
        run(env, cache_keys=keys)

    env["cache"].lookup.assert_not_called()


def test_extra_key_rejected(env):
    keys = {
        **env["keys"],
        "unknown": "a" * 64,
    }

    with pytest.raises(RecoveryError):
        run(env, cache_keys=keys)


@pytest.mark.parametrize(
    "value",
    ["invalid", None, "A" * 64, 1],
)
def test_invalid_cache_key_rejected(env, value):
    keys = {
        **env["keys"],
        "shot-004": value,
    }

    with pytest.raises(RecoveryError):
        run(env, cache_keys=keys)

    env["cache"].lookup.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shot_id", "unknown"),
        ("cache_key", "d" * 64),
        ("frame_count", 480),
        ("renderer_version", "other-renderer"),
        ("ffmpeg_version", "other-ffmpeg"),
    ],
)
def test_cache_artifact_identity_mismatch(env, field, value):
    changes = {field: value}

    if field == "frame_count":
        changes["duration_seconds"] = canonical_duration(value)

    invalid = env["artifacts"]["shot-001"].model_copy(update=changes)

    env["cache"].lookup.side_effect = None
    env["cache"].lookup.return_value = invalid

    with pytest.raises(RecoveryError):
        run(env)


def test_invalid_cache_artifact_type(env):
    env["cache"].lookup.side_effect = None
    env["cache"].lookup.return_value = {}

    with pytest.raises(RecoveryError):
        run(env)


def test_invalid_cache_artifact_model(env):
    invalid = env["artifacts"]["shot-001"].model_copy(update={"frame_count": 0})

    env["cache"].lookup.side_effect = None
    env["cache"].lookup.return_value = invalid

    with pytest.raises(RecoveryError):
        run(env)


@pytest.mark.parametrize(
    "exception",
    [
        CacheError,
        MediaValidationError,
        ProcessTimeoutError,
        ProcessCancelledError,
    ],
)
def test_operational_errors_propagate(env, exception):
    env["cache"].lookup.side_effect = exception("Synthetic operational failure.")

    with pytest.raises(exception):
        run(env)

    assert env["cache"].lookup.call_count == 1


def test_pre_cancelled_recovery(env):
    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        run(env, cancel_event=event)

    env["cache"].lookup.assert_not_called()


def test_cancellation_during_lookup(env):
    event = Event()

    def lookup(key, **kwargs):
        assert kwargs["cancel_event"] is event

        event.set()

        return env["artifacts"]["shot-001"]

    env["cache"].lookup.side_effect = lookup

    with pytest.raises(ProcessCancelledError):
        run(env, cancel_event=event)

    assert env["cache"].lookup.call_count == 1


def test_cache_store_never_called(env):
    run(env)

    env["cache"].store.assert_not_called()
