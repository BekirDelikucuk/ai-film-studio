"""Compose the local repositories and resource session for generation."""

from contextlib import AbstractAsyncContextManager, AbstractContextManager
from datetime import UTC, datetime
from uuid import uuid4

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.generation_service import GenerationService
from ai_film_studio.storyboard.application.operational_records import (
    GenerationIdentity,
    GenerationJob,
    GenerationProvenance,
    JobError,
    RevisionSource,
    SourceManifest,
)
from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages
from ai_film_studio.storyboard.application.provider_ports import LanguageModelProvider
from ai_film_studio.storyboard.application.screenplay_pipeline import ScreenplayStages
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.creative_storyboard import (
    CreativeRevision,
    CreativeStoryboard,
)
from ai_film_studio.storyboard.domain.enums import (
    JobStatus,
    ResourceState,
    RevisionOrigin,
    StageKind,
)
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import (
    PersistenceError,
    ProtectedOutputError,
    ProviderStateUncertain,
    RevisionCommittedError,
)
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.execution_stage_store import ExecutionStageStore
from ai_film_studio.storyboard.infrastructure.generation_cache import GenerationCache
from ai_film_studio.storyboard.infrastructure.job_repository import JobRepository
from ai_film_studio.storyboard.infrastructure.model_session import (
    ACTIVE_SESSION,
    UNCERTAINTY,
    ModelSession,
    ResourceSession,
    open_model_session,
)
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    read_shared_json,
)
from ai_film_studio.storyboard.infrastructure.revision_repository import (
    AcceptedStageIndex,
    RevisionRepository,
)
from ai_film_studio.storyboard.infrastructure.stage_repository import StageRepository


class LocalGenerationBackend:
    """File-backed generation operations for one authorized project."""

    def __init__(
        self,
        storage: ProjectStorage,
        coordinator: ResourceCoordinator,
        provider: LanguageModelProvider,
        settings: StoryboardSettings,
    ) -> None:
        self.storage = storage
        self.coordinator = coordinator
        self.provider = provider
        self.settings = settings
        self.jobs = JobRepository(storage)
        self.stages = StageRepository(storage)
        self.accepted = AcceptedStageIndex(storage, self.stages)
        self.cache = GenerationCache(storage, self.stages)
        self.revisions = RevisionRepository(storage)

    def project_lock(self) -> AbstractContextManager[None]:
        return self.coordinator.project_lock(self.storage.root)

    def create(self, brief: EpisodeBrief) -> GenerationJob:
        return self.jobs.create(brief)

    def transition(
        self,
        execution_id: str,
        status: JobStatus,
        *,
        resource_state: ResourceState | None = None,
        committed_revision_id: str | None = None,
        error: JobError | None = None,
    ) -> GenerationJob:
        return self.jobs.transition(
            execution_id,
            status,
            resource_state=resource_state,
            committed_revision_id=committed_revision_id,
            error=error,
        )

    def session(
        self, job: GenerationJob, budget: ExecutionBudget
    ) -> AbstractAsyncContextManager[ModelSession]:
        return open_model_session(
            self.coordinator,
            self.provider,
            self.settings,
            budget,
            execution_id=job.execution_id,
        )

    def stage_store(self, job: GenerationJob, *, use_cache: bool) -> ExecutionStageStore:
        return ExecutionStageStore(
            self.stages,
            self.accepted,
            self.jobs,
            self.cache,
            execution_id=job.execution_id,
            prior_execution_id=job.prior_execution_id,
            use_cache=use_cache,
        )

    def prepare_resume(
        self, job_id: str
    ) -> tuple[GenerationJob, EpisodeBrief, CreativeRevision | None]:
        history = self.jobs.read_history(job_id)
        previous = self.jobs.read_execution(history.latest_execution_id)
        if previous.status is JobStatus.COMPLETED:
            raise ProtectedOutputError("Completed jobs cannot be resumed.")
        brief = self.jobs.read_brief(job_id)
        with self.coordinator.shared_lock():
            state = self.coordinator.state_directory
            if read_shared_json(state, UNCERTAINTY) is not None:
                raise ProviderStateUncertain("Resolve the provider uncertainty before resuming.")
            raw = read_shared_json(state, ACTIVE_SESSION)
            if raw is not None and ResourceSession.model_validate(raw).status != "released":
                raise ProviderStateUncertain(
                    "Recover the abandoned provider session before resuming."
                )
        committed: CreativeRevision | None = None
        try:
            intent = self.revisions.read_intent(previous.execution_id)
        except FileNotFoundError:
            pass
        else:
            if intent.job_id != job_id:
                raise PersistenceError("Publication intent belongs to another job.")
            recovered = self.revisions.recover_committed(intent)
            if recovered is not None:
                committed = recovered.metadata
        if committed is None and previous.committed_revision_id is not None:
            recovered = self.revisions.read_revision(previous.committed_revision_id)
            if recovered.metadata.episode_id != brief.episode_id or recovered.sources.sources[
                0
            ].content_sha256 != content_sha256(brief):
                raise PersistenceError("Recorded committed revision does not belong to this job.")
            committed = recovered.metadata
        if previous.status not in {
            JobStatus.FAILED,
            JobStatus.CANCELLED,
            JobStatus.RESOURCE_BLOCKED,
        }:
            self.jobs.transition(
                previous.execution_id,
                JobStatus.FAILED,
                committed_revision_id=committed.revision_id if committed else None,
                resource_state=ResourceState.RELEASED
                if previous.resource_state is ResourceState.OWNED
                else previous.resource_state,
                error=JobError(
                    category="interrupted",
                    message="Execution ended before finalization.",
                    stage_id=None,
                    provider_state_uncertain=False,
                ),
            )
        return self.jobs.resume(job_id), brief, committed

    def _persist_local_stage(
        self,
        job: GenerationJob,
        kind: StageKind,
        content: StoryboardDocument,
        dependencies: tuple[str, ...],
    ) -> None:
        stage_id = kind.value.replace("_", "-")
        digest = content_sha256(content)
        identity = GenerationIdentity(
            schema_version="1.0",
            canonicalization_version="1.0",
            stage_kind=kind,
            stage_schema_version="1.0",
            input_content_sha256=digest,
            dependency_content_sha256=dependencies,
            provider_name=None,
            provider_version=None,
            model_digest=None,
            prompt_version=None,
            prompt_template_sha256=None,
            output_schema_sha256=None,
            effective_options=None,
            partition_ids=(),
            algorithm_version="1.0",
        )
        store = self.stage_store(job, use_cache=False)
        if store.reuse(stage_id, identity, type(content)) is not None:
            return
        evidence = GenerationProvenance(
            schema_version="1.0",
            stage_id=stage_id,
            execution_id=job.execution_id,
            provider_name=None,
            provider_version=None,
            model_name=None,
            model_digest=None,
            prompt_version=None,
            output_schema_version="1.0",
            algorithm_version="1.0",
            effective_options=None,
            input_content_sha256=digest,
            dependency_content_sha256=dependencies,
            generation_key_sha256=identity.generation_key(),
            output_content_sha256=digest,
            accepted_attempt_id=None,
            created_at=datetime.now(UTC),
        )
        store.accept(identity, content, evidence)

    def publish(
        self,
        job: GenerationJob,
        outline: OutlineStages,
        planned: ScreenplayStages,
        storyboard: CreativeStoryboard,
    ) -> CreativeRevision:
        brief_digest = content_sha256(outline.brief)
        allocation_digest = content_sha256(outline.allocation)
        self._persist_local_stage(
            job,
            StageKind.SCREENPLAY,
            planned.screenplay,
            (brief_digest, storyboard.outline_content_sha256, allocation_digest),
        )
        self._persist_local_stage(
            job,
            StageKind.SHOT_PLAN,
            planned.plan,
            (brief_digest, storyboard.screenplay_content_sha256),
        )
        self._persist_local_stage(
            job,
            StageKind.CREATIVE_STORYBOARD,
            storyboard,
            (
                storyboard.outline_content_sha256,
                storyboard.screenplay_content_sha256,
                storyboard.shot_plan_content_sha256,
            ),
        )
        accepted = self.accepted.read(job.execution_id)
        sources = {item.stage_id: item for item in accepted.stages}
        try:
            previous = self.revisions.read_intent(job.execution_id)
        except FileNotFoundError:
            revision_id = f"rev-{uuid4().hex}"
        else:
            revision_id = previous.revision_id
        original = self.jobs.read_history(job.job_id)
        manifest = SourceManifest(
            schema_version="1.0",
            episode_id=job.episode_id,
            revision_id=revision_id,
            sources=(
                RevisionSource(
                    kind="episode_brief",
                    document_reference=original.brief_reference,
                    content_sha256=brief_digest,
                ),
                RevisionSource(
                    kind="story_outline",
                    document_reference=sources["story-outline"].artifact_reference.rsplit("/", 1)[0]
                    + "/content.json",
                    content_sha256=storyboard.outline_content_sha256,
                ),
                RevisionSource(
                    kind="scene_allocation",
                    document_reference=sources["scene-allocation"].artifact_reference.rsplit(
                        "/", 1
                    )[0]
                    + "/content.json",
                    content_sha256=allocation_digest,
                ),
                RevisionSource(
                    kind="screenplay",
                    document_reference=sources["screenplay"].artifact_reference.rsplit("/", 1)[0]
                    + "/content.json",
                    content_sha256=storyboard.screenplay_content_sha256,
                ),
                RevisionSource(
                    kind="shot_plan",
                    document_reference=sources["shot-plan"].artifact_reference.rsplit("/", 1)[0]
                    + "/content.json",
                    content_sha256=storyboard.shot_plan_content_sha256,
                ),
            ),
        )
        intent = self.revisions.reserve(
            job.job_id,
            job.execution_id,
            revision_id=revision_id,
            content_sha256=content_sha256(storyboard),
            source_manifest_sha256=content_sha256(manifest),
        )
        metadata = CreativeRevision(
            schema_version="1.0",
            episode_id=job.episode_id,
            revision_id=revision_id,
            parent_revision_id=None,
            content_sha256=intent.content_sha256,
            source_manifest_sha256=intent.source_manifest_sha256,
            content_reference=f"creative/revisions/{revision_id}/creative-storyboard.json",
            provenance_references=tuple(
                f".storyboard/provenance/{entry.source_execution_id}/{entry.stage_id}.json"
                for entry in accepted.stages
            ),
            origin=RevisionOrigin.GENERATED,
            created_at=intent.created_at,
        )
        try:
            return self.revisions.publish(intent, metadata, storyboard, manifest).metadata
        except PersistenceError as exc:
            try:
                existing = self.revisions.read_revision(revision_id)
            except PersistenceError:
                raise exc from None
            if existing.metadata == metadata:
                raise RevisionCommittedError(revision_id) from exc
            raise


def build_generation_service(
    storage: ProjectStorage,
    coordinator: ResourceCoordinator,
    provider: LanguageModelProvider,
    settings: StoryboardSettings,
) -> GenerationService:
    """Construct the local generation service with injected provider and project scope."""
    return GenerationService(
        LocalGenerationBackend(storage, coordinator, provider, settings), settings
    )
