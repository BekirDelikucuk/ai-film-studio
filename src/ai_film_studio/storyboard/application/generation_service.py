"""Orchestrate technical generation without granting creative approval."""

import asyncio
from contextlib import AbstractAsyncContextManager, AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.operational_records import GenerationJob, JobError
from ai_film_studio.storyboard.application.outline_pipeline import (
    OutlineStages,
    generate_outline_and_allocation,
)
from ai_film_studio.storyboard.application.provider_stages import (
    OwnedModel,
    ProviderStageRunner,
    StageStore,
)
from ai_film_studio.storyboard.application.screenplay_pipeline import (
    ScreenplayStages,
    generate_screenplay_and_plan,
)
from ai_film_studio.storyboard.application.visual_pipeline import generate_visual_storyboard
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.creative_storyboard import (
    CreativeRevision,
    CreativeStoryboard,
)
from ai_film_studio.storyboard.domain.enums import JobStatus, ResourceState
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import (
    GenerationCancelled,
    ProviderStateUncertain,
    ResourceBusyError,
    RevisionCommittedError,
)


@dataclass(frozen=True, slots=True)
class GenerationResult:
    job: GenerationJob
    revision: CreativeRevision


class GenerationBackend(Protocol):
    def project_lock(self) -> AbstractContextManager[None]: ...

    def create(self, brief: EpisodeBrief) -> GenerationJob: ...

    def prepare_resume(
        self, job_id: str
    ) -> tuple[GenerationJob, EpisodeBrief, CreativeRevision | None]: ...

    def transition(
        self,
        execution_id: str,
        status: JobStatus,
        *,
        resource_state: ResourceState | None = None,
        committed_revision_id: str | None = None,
        error: JobError | None = None,
    ) -> GenerationJob: ...

    def session(
        self, job: GenerationJob, budget: ExecutionBudget
    ) -> AbstractAsyncContextManager[OwnedModel]: ...

    def stage_store(self, job: GenerationJob, *, use_cache: bool) -> StageStore: ...

    def publish(
        self,
        job: GenerationJob,
        outline: OutlineStages,
        planned: ScreenplayStages,
        storyboard: CreativeStoryboard,
    ) -> CreativeRevision: ...


class GenerationService:
    """One project-scoped generation or explicit resume execution."""

    def __init__(self, backend: GenerationBackend, settings: StoryboardSettings) -> None:
        self._backend = backend
        self._settings = StoryboardSettings.model_validate(settings)

    async def generate(self, payload: object, *, use_cache: bool = True) -> GenerationResult:
        brief = EpisodeBrief.model_validate(payload)
        with self._backend.project_lock():
            return await self._execute(self._backend.create(brief), brief, use_cache=use_cache)

    async def resume(self, job_id: str) -> GenerationResult:
        with self._backend.project_lock():
            job, brief, committed = self._backend.prepare_resume(job_id)
            return await self._execute(job, brief, use_cache=True, committed=committed)

    async def _execute(
        self,
        job: GenerationJob,
        brief: EpisodeBrief,
        *,
        use_cache: bool,
        committed: CreativeRevision | None = None,
    ) -> GenerationResult:
        execution = job.execution_id
        budget = ExecutionBudget(
            execution_seconds=self._settings.execution_deadline_seconds,
            cleanup_seconds=self._settings.cleanup_budget_seconds,
        )
        owned = False
        released = False
        try:
            self._backend.transition(execution, JobStatus.VALIDATING)
            self._backend.transition(execution, JobStatus.GENERATING)
            if committed is None:
                async with self._backend.session(job, budget) as session:
                    owned = True
                    self._backend.transition(
                        execution, JobStatus.GENERATING, resource_state=ResourceState.OWNED
                    )
                    runner = ProviderStageRunner(
                        session,
                        self._backend.stage_store(job, use_cache=use_cache),
                        self._settings,
                        execution_id=execution,
                    )
                    source = await generate_outline_and_allocation(brief, runner)
                    planned = await generate_screenplay_and_plan(
                        source, runner, safety_margin=self._settings.context_safety_margin
                    )
                    self._backend.transition(execution, JobStatus.ASSEMBLING)
                    storyboard = await generate_visual_storyboard(
                        source, planned, runner, safety_margin=self._settings.context_safety_margin
                    )
                    budget.request_timeout(self._settings.request_deadline_seconds)
                    self._backend.transition(execution, JobStatus.VERIFYING)
                    committed = self._backend.publish(job, source, planned, storyboard)
                released = True
            else:
                self._backend.transition(execution, JobStatus.ASSEMBLING)
                self._backend.transition(execution, JobStatus.VERIFYING)
            finished = self._backend.transition(
                execution,
                JobStatus.COMPLETED,
                committed_revision_id=committed.revision_id,
                resource_state=ResourceState.RELEASED if released else ResourceState.NOT_ACQUIRED,
            )
            return GenerationResult(finished, committed)
        except (Exception, asyncio.CancelledError) as exc:
            uncertain = isinstance(exc, ProviderStateUncertain) or (
                owned and isinstance(exc, asyncio.CancelledError)
            )
            cancelled = isinstance(exc, (asyncio.CancelledError, GenerationCancelled))
            status = (
                JobStatus.CANCELLED
                if cancelled
                else JobStatus.RESOURCE_BLOCKED
                if uncertain or isinstance(exc, ResourceBusyError)
                else JobStatus.FAILED
            )
            revision_id = (
                exc.revision_id
                if isinstance(exc, RevisionCommittedError)
                else committed.revision_id
                if committed
                else None
            )
            message = (
                str(exc)
                .strip()
                .encode("utf-8", errors="replace")[:2048]
                .decode("utf-8", errors="ignore")
            )
            try:
                self._backend.transition(
                    execution,
                    status,
                    committed_revision_id=revision_id,
                    resource_state=(
                        ResourceState.UNCERTAIN
                        if uncertain
                        else ResourceState.RELEASED
                        if owned
                        else ResourceState.NOT_ACQUIRED
                    ),
                    error=JobError(
                        category=type(exc).__name__,
                        message=message or "Generation interrupted.",
                        stage_id=None,
                        provider_state_uncertain=uncertain,
                    ),
                )
            except Exception as record_failure:
                exc.add_note(
                    f"Could not persist terminal execution state: {type(record_failure).__name__}"
                )
            if revision_id is not None and not isinstance(exc, RevisionCommittedError):
                raise RevisionCommittedError(revision_id) from exc
            raise
