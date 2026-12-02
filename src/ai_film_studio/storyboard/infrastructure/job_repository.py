"""Persistence for logical jobs, immutable briefs and ordered executions."""

from datetime import UTC, datetime
from typing import TypeVar
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.operational_records import (
    GenerationJob,
    JobError,
    JobExecutionReference,
    JobHistory,
    JobId,
)
from ai_film_studio.storyboard.application.provider_ports import ExecutionId
from ai_film_studio.storyboard.domain.enums import JobStatus, ResourceState
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

Document = TypeVar("Document", bound=StoryboardDocument)
_JOB_ID = TypeAdapter(JobId)
_EXECUTION_ID = TypeAdapter(ExecutionId)
_FAILURE = {JobStatus.FAILED, JobStatus.CANCELLED, JobStatus.RESOURCE_BLOCKED}
_TERMINAL = {*_FAILURE, JobStatus.COMPLETED}
_NEXT = {
    JobStatus.PENDING: JobStatus.VALIDATING,
    JobStatus.VALIDATING: JobStatus.GENERATING,
    JobStatus.GENERATING: JobStatus.ASSEMBLING,
    JobStatus.ASSEMBLING: JobStatus.VERIFYING,
    JobStatus.VERIFYING: JobStatus.COMPLETED,
}


def _job_directory(job_id: str) -> str:
    return f".storyboard/jobs/{_JOB_ID.validate_python(job_id, strict=True)}"


def _execution_reference(execution_id: str) -> str:
    return f".storyboard/executions/{_EXECUTION_ID.validate_python(execution_id, strict=True)}.json"


class JobRepository:
    """Manage job state while the caller holds the project write lock."""

    def __init__(self, storage: ProjectStorage) -> None:
        self._storage = storage

    def _read(self, reference: str, model_type: type[Document]) -> Document:
        try:
            return model_type.model_validate(self._storage.read_json(reference))
        except (FileNotFoundError, ValidationError) as exc:
            raise PersistenceError(f"Missing or invalid job record: {reference}") from exc

    def create(self, brief: EpisodeBrief) -> GenerationJob:
        """Publish an immutable brief snapshot and the first execution."""
        brief = EpisodeBrief.model_validate(brief)
        job_id = f"job-{uuid4().hex}"
        root = _job_directory(job_id)
        brief_reference = f"{root}/episode-brief.json"
        digest = content_sha256(brief)
        job = self._new_execution(job_id, brief, digest, prior=None)
        execution = JobExecutionReference(
            execution_id=job.execution_id, record_reference=_execution_reference(job.execution_id)
        )
        history = JobHistory(
            schema_version="1.0",
            job_id=job_id,
            episode_id=brief.episode_id,
            brief_content_sha256=digest,
            brief_reference=brief_reference,
            executions=(execution,),
            latest_execution_id=job.execution_id,
            created_at=job.created_at,
            updated_at=job.created_at,
        )
        self._storage.publish_json(brief_reference, brief)
        self._storage.publish_json(execution.record_reference, job)
        self._storage.publish_json(f"{root}/history.json", history)
        return job

    def read_history(self, job_id: str) -> JobHistory:
        root = _job_directory(job_id)
        history = self._read(f"{root}/history.json", JobHistory)
        if history.job_id != job_id or history.brief_reference != f"{root}/episode-brief.json":
            raise PersistenceError("Job history references an incompatible brief snapshot.")
        for entry in history.executions:
            if entry.record_reference != _execution_reference(entry.execution_id):
                raise PersistenceError(
                    "Job history contains an execution outside its authorized scope."
                )
        return history

    def read_brief(self, job_id: str) -> EpisodeBrief:
        return self._verified_brief(self.read_history(job_id))

    def _verified_brief(self, history: JobHistory) -> EpisodeBrief:
        brief = self._read(history.brief_reference, EpisodeBrief)
        if (
            brief.episode_id != history.episode_id
            or content_sha256(brief) != history.brief_content_sha256
        ):
            raise PersistenceError("The saved brief identity differs from job history.")
        return brief

    def read_execution(self, execution_id: str) -> GenerationJob:
        job = self._read(_execution_reference(execution_id), GenerationJob)
        if job.execution_id != execution_id:
            raise PersistenceError("Execution record does not match its reference.")
        return job

    def resume(self, job_id: str, *, expected_brief: EpisodeBrief | None = None) -> GenerationJob:
        """Append a new execution without rewriting its predecessor."""
        history = self.read_history(job_id)
        if len(history.executions) >= 256:
            raise PersistenceError("The job has reached its 256-execution history limit.")
        brief = self._verified_brief(history)
        if (
            expected_brief is not None
            and content_sha256(expected_brief) != history.brief_content_sha256
        ):
            raise PersistenceError("The supplied brief differs from the immutable job brief.")
        prior: str | None = None
        for entry in history.executions:
            recorded = self.read_execution(entry.execution_id)
            if (
                recorded.job_id != job_id
                or recorded.episode_id != brief.episode_id
                or recorded.brief_content_sha256 != history.brief_content_sha256
                or recorded.prior_execution_id != prior
                or recorded.status not in _TERMINAL
            ):
                raise PersistenceError(
                    "Resolve incomplete or incompatible execution history before resume."
                )
            prior = entry.execution_id
        if recorded.status is JobStatus.COMPLETED:
            raise ProtectedOutputError("Completed jobs cannot be resumed.")
        execution = self._new_execution(job_id, brief, history.brief_content_sha256, prior=prior)
        entry = JobExecutionReference(
            execution_id=execution.execution_id,
            record_reference=_execution_reference(execution.execution_id),
        )
        updated = JobHistory.model_validate(
            {
                **history.model_dump(),
                "executions": (*history.executions, entry),
                "latest_execution_id": execution.execution_id,
                "updated_at": execution.created_at,
            }
        )
        self._storage.publish_json(entry.record_reference, execution)
        self._storage.replace_json(f"{_job_directory(job_id)}/history.json", updated)
        return execution

    def transition(
        self,
        execution_id: str,
        status: JobStatus,
        *,
        stage_id: str | None = None,
        attempt_id: str | None = None,
        resource_state: ResourceState | None = None,
        committed_revision_id: str | None = None,
        error: JobError | None = None,
    ) -> GenerationJob:
        """Advance a legal state or append progress without modifying terminal evidence."""
        previous = self.read_execution(execution_id)
        if previous.status in _TERMINAL:
            raise ProtectedOutputError("Terminal execution records cannot be modified.")
        if (
            status != previous.status
            and status not in _FAILURE
            and status != _NEXT[previous.status]
        ):
            raise PersistenceError("Execution state transition is not allowed.")
        if previous.committed_revision_id is not None and (
            committed_revision_id is not None
            and committed_revision_id != previous.committed_revision_id
        ):
            raise ProtectedOutputError("The recorded committed revision cannot be replaced.")
        stages = previous.accepted_stage_ids
        if stage_id is not None and stage_id not in stages:
            stages = (*stages, stage_id)
        attempts = previous.attempt_ids
        if attempt_id is not None and attempt_id not in attempts:
            attempts = (*attempts, attempt_id)
        try:
            updated = GenerationJob.model_validate(
                {
                    **previous.model_dump(),
                    "status": status,
                    "accepted_stage_ids": stages,
                    "attempt_ids": attempts,
                    "resource_state": resource_state or previous.resource_state,
                    "committed_revision_id": committed_revision_id
                    or previous.committed_revision_id,
                    "error": error,
                    "updated_at": datetime.now(UTC),
                }
            )
        except ValidationError as exc:
            raise PersistenceError(
                "New execution state lacks required completion evidence."
            ) from exc
        self._storage.replace_json(_execution_reference(execution_id), updated)
        return updated

    @staticmethod
    def _new_execution(
        job_id: str, brief: EpisodeBrief, digest: str, *, prior: str | None
    ) -> GenerationJob:
        now = datetime.now(UTC)
        return GenerationJob(
            schema_version="1.0",
            job_id=job_id,
            episode_id=brief.episode_id,
            execution_id=f"exec-{uuid4().hex}",
            prior_execution_id=prior,
            brief_content_sha256=digest,
            status=JobStatus.PENDING,
            accepted_stage_ids=(),
            attempt_ids=(),
            resource_state=ResourceState.NOT_ACQUIRED,
            created_at=now,
            updated_at=now,
            error=None,
            committed_revision_id=None,
        )
