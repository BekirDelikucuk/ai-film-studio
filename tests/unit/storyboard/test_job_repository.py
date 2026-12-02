"""Logical job snapshots, resume history and terminal protection."""

from importlib import import_module
from pathlib import Path

import pytest

from ai_film_studio.storyboard.domain.enums import JobStatus, ResourceState
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage


def repo(root: Path):
    module = import_module("ai_film_studio.storyboard.infrastructure.job_repository")
    return module.JobRepository(ProjectStorage(root))


def brief(title: str = "Pilot") -> EpisodeBrief:
    return EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title=title,
        premise="A signal arrives.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=120,
        target_shot_count=1,
    )


def test_resume_creates_a_new_execution_from_the_immutable_brief(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    first = jobs.create(brief())
    jobs.transition(first.execution_id, JobStatus.FAILED)
    with pytest.raises(PersistenceError, match="immutable job brief"):
        jobs.resume(first.job_id, expected_brief=brief("Changed"))
    second = jobs.resume(first.job_id)
    assert second.execution_id != first.execution_id
    assert second.prior_execution_id == first.execution_id
    assert second.brief_content_sha256 == first.brief_content_sha256
    assert jobs.read_brief(first.job_id) == brief()
    history = jobs.read_history(first.job_id)
    assert [item.execution_id for item in history.executions] == [
        first.execution_id,
        second.execution_id,
    ]
    assert jobs.read_execution(first.execution_id).status is JobStatus.FAILED


def test_rejects_skipped_and_terminal_transitions(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    job = jobs.create(brief())
    with pytest.raises(PersistenceError):
        jobs.transition(job.execution_id, JobStatus.GENERATING)
    jobs.transition(job.execution_id, JobStatus.VALIDATING)
    jobs.transition(job.execution_id, JobStatus.CANCELLED)
    with pytest.raises(ProtectedOutputError):
        jobs.transition(job.execution_id, JobStatus.VALIDATING)


def test_completion_requires_committed_revision_and_resolved_resources(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    job = jobs.create(brief())
    for status in (
        JobStatus.VALIDATING,
        JobStatus.GENERATING,
        JobStatus.ASSEMBLING,
        JobStatus.VERIFYING,
    ):
        jobs.transition(job.execution_id, status)
    with pytest.raises(PersistenceError):
        jobs.transition(job.execution_id, JobStatus.COMPLETED)
    revision = "rev-" + "a" * 32
    finished = jobs.transition(
        job.execution_id,
        JobStatus.COMPLETED,
        committed_revision_id=revision,
        resource_state=ResourceState.RELEASED,
    )
    assert finished.committed_revision_id == revision
    with pytest.raises(ProtectedOutputError, match="Completed jobs"):
        jobs.resume(job.job_id)


def test_resume_rejects_nonterminal_history(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    execution = jobs.create(brief())
    with pytest.raises(PersistenceError, match="incomplete or incompatible"):
        jobs.resume(execution.job_id)
    assert jobs.read_execution(execution.execution_id).status is JobStatus.PENDING


def test_resume_rejects_full_execution_history_before_allocating(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    first = jobs.create(brief())
    jobs.transition(first.execution_id, JobStatus.FAILED)
    history = jobs.read_history(first.job_id).model_dump(mode="json")
    older = [
        {
            "execution_id": f"exec-{index:032x}",
            "record_reference": f".storyboard/executions/exec-{index:032x}.json",
        }
        for index in range(255)
    ]
    history["executions"] = [*older, *history["executions"]]
    storage = ProjectStorage(tmp_path)
    reference = f".storyboard/jobs/{first.job_id}/history.json"
    storage.replace_json(reference, history)
    prior = storage.read_bytes(reference)
    executions = list((tmp_path / ".storyboard" / "executions").iterdir())

    with pytest.raises(PersistenceError, match="256-execution history limit"):
        jobs.resume(first.job_id)

    assert storage.read_bytes(reference) == prior
    assert list((tmp_path / ".storyboard" / "executions").iterdir()) == executions


def test_resume_rejects_a_changed_saved_brief(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    execution = jobs.create(brief())
    jobs.transition(execution.execution_id, JobStatus.FAILED)
    history = jobs.read_history(execution.job_id)
    snapshot = ProjectStorage(tmp_path).resolve(history.brief_reference)
    snapshot.write_text(brief("Different").model_dump_json(), encoding="utf-8")
    with pytest.raises(PersistenceError, match="saved brief identity"):
        jobs.resume(execution.job_id)
    assert jobs.read_history(execution.job_id) == history


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("job_id", "job-" + "f" * 32, "incompatible brief snapshot"),
        ("brief_reference", ".storyboard/elsewhere/brief.json", "incompatible brief snapshot"),
        ("execution_scope", ".storyboard/elsewhere/execution.json", "outside its authorized scope"),
    ],
)
def test_job_history_rejects_rebound_references(
    tmp_path: Path, field: str, value: str, message: str
) -> None:
    jobs = repo(tmp_path)
    execution = jobs.create(brief())
    history = jobs.read_history(execution.job_id).model_dump(mode="json")
    if field == "execution_scope":
        history["executions"][0]["record_reference"] = value
    else:
        history[field] = value
    ProjectStorage(tmp_path).replace_json(
        f".storyboard/jobs/{execution.job_id}/history.json", history
    )

    with pytest.raises(PersistenceError, match=message):
        jobs.read_history(execution.job_id)
    assert jobs.read_execution(execution.execution_id) == execution


def test_execution_record_must_match_its_storage_identity(tmp_path: Path) -> None:
    jobs = repo(tmp_path)
    execution = jobs.create(brief())
    reference = jobs.read_history(execution.job_id).executions[0].record_reference
    copied = execution.model_copy(update={"execution_id": "exec-" + "f" * 32})
    ProjectStorage(tmp_path).replace_json(reference, copied)

    with pytest.raises(PersistenceError, match="does not match its reference"):
        jobs.read_execution(execution.execution_id)
