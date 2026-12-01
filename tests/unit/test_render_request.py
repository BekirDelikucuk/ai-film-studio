"""Permanent tests for render requests and successful results."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    ManifestError,
    OutputCommittedError,
    RenderError,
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
from ai_film_studio.domain.render_request import (
    RenderRequest,
    RenderResult,
)

TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def storyboard():
    return Storyboard(
        schema_version="1.0",
        storyboard_id="pilot-001",
        title="Render Request Test",
        shots=(
            Shot(
                shot_id="shot-001",
                image_path="assets/001.png",
                duration_frames=240,
            ),
            Shot(
                shot_id="shot-002",
                image_path="assets/002.png",
                duration_frames=120,
            ),
        ),
    )


@pytest.fixture
def request_data(storyboard):
    return {
        "storyboard": storyboard,
        "output_path": "pilot.mp4",
    }


@pytest.fixture
def completed_job(storyboard):
    artifacts = tuple(
        RenderArtifact(
            shot_id=shot.shot_id,
            cache_key=f"{index:064x}",
            file_path=f"cache/{index}.mkv",
            file_hash="a" * 64,
            frame_count=shot.frame_count,
            duration_seconds=canonical_duration(shot.frame_count),
            file_size_bytes=1024,
            renderer_version="intermediate-renderer-1",
            ffmpeg_version="ffmpeg version test",
            created_at=TIME,
        )
        for index, shot in enumerate(storyboard.shots, 1)
    )

    return RenderJob(
        schema_version="1.0",
        job_id="job-001",
        storyboard_id=storyboard.storyboard_id,
        storyboard_hash="b" * 64,
        status=RenderStatus.COMPLETED,
        created_at=TIME,
        updated_at=TIME,
        output_path="output/pilot.mp4",
        completed_shots=tuple(shot.shot_id for shot in storyboard.shots),
        artifacts=artifacts,
    )


@pytest.fixture
def result_data(completed_job):
    return {
        "job": completed_job,
        "output_path": completed_job.output_path,
        "total_shots": 2,
        "total_frames": 360,
        "cache_hits": 1,
        "rendered_shots": 1,
        "elapsed_seconds": 12.5,
    }


def test_request_defaults(request_data):
    request = RenderRequest.model_validate(request_data)

    assert request.overwrite is False
    assert request.use_cache is True
    assert request.previous_job_id is None
    assert request.profile == OutputProfile()
    assert request.total_frames == 360
    assert request.total_shots == 2


def test_explicit_request_options(request_data):
    request_data.update(
        overwrite=True,
        use_cache=False,
        previous_job_id="job-previous",
        profile=OutputProfile(crf=18),
    )

    request = RenderRequest.model_validate(request_data)

    assert request.overwrite
    assert not request.use_cache
    assert request.previous_job_id == "job-previous"
    assert request.profile.crf == 18


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("output_path", ""),
        ("output_path", " "),
        ("output_path", None),
        ("output_path", 123),
        ("overwrite", 1),
        ("overwrite", 0),
        ("overwrite", "true"),
        ("overwrite", None),
        ("use_cache", 1),
        ("use_cache", "false"),
        ("use_cache", None),
        ("previous_job_id", ""),
        ("previous_job_id", " "),
        ("previous_job_id", 123),
        ("storyboard", None),
        ("profile", None),
        ("unexpected", True),
    ],
)
def test_invalid_request_fields(request_data, field, value):
    request_data[field] = value

    with pytest.raises(ValidationError):
        RenderRequest.model_validate(request_data)


def test_invalid_storyboard_instance_revalidated(request_data, storyboard):
    request_data["storyboard"] = storyboard.model_copy(update={"shots": ()})

    with pytest.raises(ValidationError):
        RenderRequest.model_validate(request_data)


def test_invalid_profile_instance_revalidated(request_data):
    request_data["profile"] = OutputProfile().model_copy(update={"crf": 99})

    with pytest.raises(ValidationError):
        RenderRequest.model_validate(request_data)


def test_request_is_immutable(request_data):
    request = RenderRequest.model_validate(request_data)

    with pytest.raises(ValidationError):
        request.overwrite = True


def test_request_instance_revalidation(request_data):
    request = RenderRequest.model_validate(request_data)

    invalid = request.model_copy(update={"use_cache": "false"})

    with pytest.raises(ValidationError):
        RenderRequest.model_validate(invalid)


def test_request_json_round_trip(request_data):
    request = RenderRequest.model_validate(request_data)

    assert RenderRequest.model_validate_json(request.model_dump_json()) == request


def test_successful_result(result_data):
    result = RenderResult.model_validate(result_data)

    assert result.job.status == RenderStatus.COMPLETED
    assert result.cache_hit_ratio == 0.5
    assert result.media_duration_seconds == 15
    assert result.elapsed_seconds == 12.5


@pytest.mark.parametrize(
    ("hits", "rendered"),
    [(0, 2), (1, 1), (2, 0)],
)
def test_result_cache_partitions(result_data, hits, rendered):
    result_data.update(
        cache_hits=hits,
        rendered_shots=rendered,
    )

    result = RenderResult.model_validate(result_data)

    assert result.cache_hit_ratio == hits / 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("output_path", "different.mp4"),
        ("output_path", ""),
        ("total_shots", 0),
        ("total_shots", 3),
        ("total_shots", True),
        ("total_frames", 0),
        ("total_frames", 361),
        ("total_frames", 360.0),
        ("cache_hits", -1),
        ("cache_hits", 2),
        ("cache_hits", True),
        ("rendered_shots", -1),
        ("rendered_shots", 2),
        ("rendered_shots", False),
        ("elapsed_seconds", -1),
        ("elapsed_seconds", float("inf")),
        ("elapsed_seconds", float("-inf")),
        ("elapsed_seconds", float("nan")),
        ("elapsed_seconds", True),
        ("elapsed_seconds", "12.5"),
        ("elapsed_seconds", None),
        ("elapsed_seconds", 10**400),
        ("unexpected", True),
    ],
)
def test_invalid_result_fields(result_data, field, value):
    result_data[field] = value

    with pytest.raises(ValidationError):
        RenderResult.model_validate(result_data)


@pytest.mark.parametrize(
    "elapsed",
    [0, 1, 1.5, 999.25],
)
def test_valid_elapsed_seconds(result_data, elapsed):
    result_data["elapsed_seconds"] = elapsed

    result = RenderResult.model_validate(result_data)

    assert result.elapsed_seconds == elapsed


def test_incomplete_job_rejected(result_data, completed_job):
    result_data["job"] = completed_job.model_copy(update={"status": RenderStatus.VERIFYING})

    with pytest.raises(ValidationError):
        RenderResult.model_validate(result_data)


def test_result_is_immutable(result_data):
    result = RenderResult.model_validate(result_data)

    with pytest.raises(ValidationError):
        result.cache_hits = 2


def test_result_json_round_trip(result_data):
    result = RenderResult.model_validate(result_data)

    assert RenderResult.model_validate_json(result.model_dump_json()) == result


def test_output_committed_error():
    cause = ManifestError("Synthetic persistence failure.")

    error = OutputCommittedError(
        job_id="job-001",
        output_path="output/pilot.mp4",
        persistence_error=cause,
    )

    assert isinstance(error, RenderError)
    assert error.job_id == "job-001"
    assert error.output_path == "output/pilot.mp4"
    assert error.persistence_error is cause
    assert "published" in str(error)
    assert "Synthetic persistence failure." in str(error)
