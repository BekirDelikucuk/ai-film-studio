"""Tests for immutable recovery state partitions."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.recovery import RecoveryState
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    canonical_duration,
)


def artifact(shot_id):
    return RenderArtifact(
        shot_id=shot_id,
        cache_key="a" * 64,
        file_path=f".cache/{shot_id}.mkv",
        file_hash="b" * 64,
        frame_count=240,
        duration_seconds=canonical_duration(240),
        file_size_bytes=1024,
        renderer_version="intermediate-renderer-1",
        ffmpeg_version="ffmpeg version test",
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    )


@pytest.fixture
def payload():
    return {
        "previous_job_id": "job-001",
        "storyboard_id": "pilot-001",
        "storyboard_hash": "c" * 64,
        "shot_ids": (
            "shot-001",
            "shot-002",
            "shot-003",
        ),
        "reusable_artifacts": (
            artifact("shot-001"),
            artifact("shot-003"),
        ),
        "pending_shot_ids": ("shot-002",),
    }


def test_valid_mixed_partition(payload):
    result = RecoveryState.model_validate(payload)

    assert result.reusable_shot_ids == ("shot-001", "shot-003")

    assert result.pending_shot_ids == ("shot-002",)

    assert result.total_shot_count == 3
    assert result.reusable_shot_count == 2
    assert result.pending_shot_count == 1
    assert result.reusable_frame_count == 480
    assert not result.all_shots_reusable


def test_all_pending(payload):
    payload["reusable_artifacts"] = ()
    payload["pending_shot_ids"] = payload["shot_ids"]

    result = RecoveryState.model_validate(payload)

    assert result.reusable_shot_count == 0
    assert result.reusable_frame_count == 0
    assert result.pending_shot_count == 3


def test_all_reusable(payload):
    payload["reusable_artifacts"] = tuple(artifact(shot_id) for shot_id in payload["shot_ids"])

    payload["pending_shot_ids"] = ()

    result = RecoveryState.model_validate(payload)

    assert result.all_shots_reusable
    assert result.reusable_frame_count == 720


def test_previous_job_optional(payload):
    payload["previous_job_id"] = None

    result = RecoveryState.model_validate(payload)

    assert result.previous_job_id is None


def test_json_round_trip(payload):
    state = RecoveryState.model_validate(payload)

    assert RecoveryState.model_validate_json(state.model_dump_json()) == state


def test_list_collections_normalized(payload):
    for field in (
        "shot_ids",
        "reusable_artifacts",
        "pending_shot_ids",
    ):
        payload[field] = list(payload[field])

    result = RecoveryState.model_validate(payload)

    assert isinstance(result.shot_ids, tuple)
    assert isinstance(result.reusable_artifacts, tuple)
    assert isinstance(result.pending_shot_ids, tuple)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("previous_job_id", ""),
        ("previous_job_id", " "),
        ("previous_job_id", 1),
        ("storyboard_id", ""),
        ("storyboard_id", " "),
        ("storyboard_id", None),
        ("storyboard_hash", ""),
        ("storyboard_hash", "a" * 63),
        ("storyboard_hash", "A" * 64),
        ("storyboard_hash", "g" * 64),
        ("shot_ids", ()),
        ("shot_ids", ("",)),
        ("shot_ids", (" ",)),
        ("shot_ids", ("shot-001", "shot-001")),
        ("shot_ids", "shot-001"),
        ("shot_ids", None),
        ("pending_shot_ids", ("shot-002", "shot-002")),
        ("pending_shot_ids", ("unknown",)),
        ("pending_shot_ids", ()),
        ("pending_shot_ids", ("shot-001", "shot-002")),
        ("unexpected", True),
    ],
)
def test_invalid_partition_or_identity(payload, field, value):
    payload[field] = value

    with pytest.raises(ValidationError):
        RecoveryState.model_validate(payload)


def test_duplicate_reusable_artifact(payload):
    payload["reusable_artifacts"] = (
        artifact("shot-001"),
        artifact("shot-001"),
        artifact("shot-003"),
    )

    with pytest.raises(ValidationError):
        RecoveryState.model_validate(payload)


def test_unknown_reusable_artifact(payload):
    payload["reusable_artifacts"] = (
        artifact("shot-001"),
        artifact("unknown"),
    )

    with pytest.raises(ValidationError):
        RecoveryState.model_validate(payload)


def test_reusable_order_required(payload):
    payload["reusable_artifacts"] = tuple(reversed(payload["reusable_artifacts"]))

    with pytest.raises(
        ValidationError,
        match="storyboard order",
    ):
        RecoveryState.model_validate(payload)


def test_pending_order_required(payload):
    payload["reusable_artifacts"] = ()

    payload["pending_shot_ids"] = tuple(reversed(payload["shot_ids"]))

    with pytest.raises(
        ValidationError,
        match="storyboard order",
    ):
        RecoveryState.model_validate(payload)


def test_invalid_nested_artifact(payload):
    invalid = artifact("shot-001").model_copy(update={"frame_count": 0})

    payload["reusable_artifacts"] = (
        invalid,
        artifact("shot-003"),
    )

    with pytest.raises(ValidationError):
        RecoveryState.model_validate(payload)


def test_state_is_frozen(payload):
    result = RecoveryState.model_validate(payload)

    with pytest.raises(ValidationError):
        result.storyboard_id = "different"


def test_invalid_instance_revalidated(payload):
    result = RecoveryState.model_validate(payload)

    invalid = result.model_copy(update={"pending_shot_ids": ()})

    with pytest.raises(ValidationError):
        RecoveryState.model_validate(invalid)


def test_derived_properties_not_serialized(payload):
    result = RecoveryState.model_validate(payload)

    data = result.model_dump()

    assert "reusable_shot_count" not in data
    assert "reusable_frame_count" not in data
    assert "all_shots_reusable" not in data
