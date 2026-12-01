"""Tests for immutable and consistent render progress events."""

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.progress import (
    ProgressKind,
    RenderProgress,
)


@pytest.fixture
def payload():
    return {
        "job_id": "job-001",
        "status": RenderStatus.RENDERING,
        "kind": ProgressKind.SHOT_REUSED,
        "total_shots": 2,
        "total_frames": 360,
        "completed_shots": 1,
        "completed_frames": 240,
        "cache_hits": 1,
        "rendered_shots": 0,
        "shot_id": "shot-001",
    }


def test_mixed_duration_progress(payload):
    progress = RenderProgress.model_validate(payload)

    assert progress.shot_completion_percent == 50

    assert progress.frame_completion_percent == (pytest.approx(66.6666666667))

    assert not progress.is_completed


@pytest.mark.parametrize(
    "status",
    [RenderStatus.PENDING, RenderStatus.VALIDATING],
)
def test_initial_progress(status):
    progress = RenderProgress(
        job_id="job-001",
        status=status,
        kind=ProgressKind.STATE_CHANGED,
        total_shots=2,
        total_frames=360,
    )

    assert progress.completed_shots == 0
    assert progress.completed_frames == 0
    assert progress.shot_completion_percent == 0
    assert progress.frame_completion_percent == 0


@pytest.mark.parametrize(
    "status",
    [
        RenderStatus.RENDERING,
        RenderStatus.COMPOSING,
        RenderStatus.VERIFYING,
        RenderStatus.COMPLETED,
    ],
)
def test_all_shots_finished(payload, status):
    payload.update(
        status=status,
        kind=ProgressKind.STATE_CHANGED,
        completed_shots=2,
        completed_frames=360,
        cache_hits=1,
        rendered_shots=1,
        shot_id=None,
    )

    progress = RenderProgress.model_validate(payload)

    assert progress.shot_completion_percent == 100
    assert progress.frame_completion_percent == 100

    assert progress.is_completed == (status == RenderStatus.COMPLETED)


@pytest.mark.parametrize(
    "status",
    [RenderStatus.FAILED, RenderStatus.CANCELLED],
)
def test_terminal_partial_progress(payload, status):
    payload.update(
        status=status,
        kind=ProgressKind.STATE_CHANGED,
        shot_id=None,
        message="Interrupted.",
    )

    progress = RenderProgress.model_validate(payload)

    assert progress.completed_shots == 1
    assert not progress.is_completed


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("job_id", ""),
        ("job_id", " "),
        ("job_id", None),
        ("shot_id", ""),
        ("shot_id", " "),
        ("message", ""),
        ("message", " "),
        ("total_shots", 0),
        ("total_shots", -1),
        ("total_shots", True),
        ("total_frames", 0),
        ("total_frames", True),
        ("completed_shots", 3),
        ("completed_shots", -1),
        ("completed_shots", True),
        ("completed_frames", 361),
        ("completed_frames", -1),
        ("completed_frames", 0),
        ("completed_frames", 240.0),
        ("cache_hits", 0),
        ("cache_hits", 2),
        ("cache_hits", -1),
        ("rendered_shots", 1),
        ("rendered_shots", -1),
        ("status", RenderStatus.PENDING),
        ("status", RenderStatus.VALIDATING),
        ("status", RenderStatus.COMPOSING),
        ("status", RenderStatus.VERIFYING),
        ("status", RenderStatus.COMPLETED),
        ("shot_id", None),
        ("unexpected", True),
    ],
)
def test_invalid_progress_fields(payload, field, value):
    payload[field] = value

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_total_frames_require_positive_budget_per_shot():
    with pytest.raises(ValidationError):
        RenderProgress(
            job_id="job-001",
            status=RenderStatus.PENDING,
            kind=ProgressKind.STATE_CHANGED,
            total_shots=3,
            total_frames=2,
        )


def test_completed_frames_require_completed_shots():
    with pytest.raises(ValidationError):
        RenderProgress(
            job_id="job-001",
            status=RenderStatus.RENDERING,
            kind=ProgressKind.STATE_CHANGED,
            total_shots=2,
            total_frames=360,
            completed_frames=10,
        )


@pytest.mark.parametrize(
    ("shots", "frames", "hits"),
    [
        (1, 360, 1),
        (2, 240, 2),
    ],
)
def test_frame_and_shot_completion_must_agree(payload, shots, frames, hits):
    payload.update(
        completed_shots=shots,
        completed_frames=frames,
        cache_hits=hits,
    )

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_shot_started_event():
    progress = RenderProgress(
        job_id="job-001",
        status=RenderStatus.RENDERING,
        kind=ProgressKind.SHOT_STARTED,
        total_shots=2,
        total_frames=360,
        shot_id="shot-001",
    )

    assert progress.completed_shots == 0


def test_no_shot_start_after_all_complete(payload):
    payload.update(
        kind=ProgressKind.SHOT_STARTED,
        completed_shots=2,
        completed_frames=360,
        cache_hits=2,
    )

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_rendered_event_requires_new_render(payload):
    payload["kind"] = ProgressKind.SHOT_RENDERED

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_reused_event_requires_cache_hit(payload):
    payload.update(
        cache_hits=0,
        rendered_shots=1,
    )

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_valid_rendered_event(payload):
    payload.update(
        kind=ProgressKind.SHOT_RENDERED,
        cache_hits=0,
        rendered_shots=1,
    )

    progress = RenderProgress.model_validate(payload)

    assert progress.rendered_shots == 1


def test_shot_event_wrong_status():
    with pytest.raises(ValidationError):
        RenderProgress(
            job_id="job-001",
            status=RenderStatus.PENDING,
            kind=ProgressKind.SHOT_STARTED,
            total_shots=2,
            total_frames=360,
            shot_id="shot-001",
        )


@pytest.mark.parametrize(
    "status",
    [RenderStatus.VERIFYING, RenderStatus.COMPLETED],
)
def test_valid_publication_event(payload, status):
    payload.update(
        status=status,
        kind=ProgressKind.OUTPUT_PUBLISHED,
        completed_shots=2,
        completed_frames=360,
        cache_hits=1,
        rendered_shots=1,
        shot_id=None,
    )

    progress = RenderProgress.model_validate(payload)

    assert progress.kind == ProgressKind.OUTPUT_PUBLISHED


def test_premature_publication_event(payload):
    payload["kind"] = ProgressKind.OUTPUT_PUBLISHED

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_warning_requires_message(payload):
    payload["kind"] = ProgressKind.WARNING

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(payload)


def test_valid_warning_event(payload):
    payload.update(
        kind=ProgressKind.WARNING,
        message="Synthetic observer warning.",
    )

    progress = RenderProgress.model_validate(payload)

    assert progress.message == "Synthetic observer warning."


def test_progress_is_immutable(payload):
    progress = RenderProgress.model_validate(payload)

    with pytest.raises(ValidationError):
        progress.completed_frames = 360


def test_invalid_progress_instance_revalidated(payload):
    progress = RenderProgress.model_validate(payload)

    invalid = progress.model_copy(update={"completed_frames": 999})

    with pytest.raises(ValidationError):
        RenderProgress.model_validate(invalid)
