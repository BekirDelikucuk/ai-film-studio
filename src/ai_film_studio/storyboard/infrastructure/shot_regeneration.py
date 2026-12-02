"""Local execution and provenance for fresh selective visual regeneration."""

from dataclasses import dataclass
from uuid import uuid4

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.operational_records import (
    GenerationAttempt,
    GenerationIdentity,
    GenerationProvenance,
)
from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages
from ai_film_studio.storyboard.application.provider_ports import LanguageModelProvider
from ai_film_studio.storyboard.application.provider_stages import ProviderStageRunner
from ai_film_studio.storyboard.application.screenplay_pipeline import ScreenplayStages
from ai_film_studio.storyboard.application.visual_pipeline import regenerate_visual_shot
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeRevision
from ai_film_studio.storyboard.domain.enums import RevisionOrigin
from ai_film_studio.storyboard.domain.errors import CreativeValidationError, ProtectedOutputError
from ai_film_studio.storyboard.domain.json_codec import normalize_text
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.model_session import open_model_session
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository
from ai_film_studio.storyboard.infrastructure.stage_repository import (
    Document,
    StageRepository,
    verify_stage_identity,
)


@dataclass(frozen=True, slots=True)
class RegenerationResult:
    revision: CreativeRevision
    identical_content: bool


class _FreshStageStore:
    def __init__(self, stages: StageRepository) -> None:
        self.stages = stages

    def reuse(
        self, stage_id: str, identity: GenerationIdentity, model_type: type[Document]
    ) -> Document | None:
        return None

    def record_attempt(self, attempt: GenerationAttempt, *, diagnostic: bytes | None) -> None:
        self.stages.record_attempt(attempt, diagnostic=diagnostic)

    def accept(
        self,
        identity: GenerationIdentity,
        content: StoryboardDocument,
        provenance: GenerationProvenance,
    ) -> None:
        accepted = self.stages.publish_stage(identity.stage_kind, content, provenance)
        evidence = self.stages.read_evidence(accepted, identity.stage_kind, type(content))
        verify_stage_identity(identity, evidence)


class ShotRegenerator:
    """Publish fresh selected-shot visuals under a new unapproved revision identity."""

    def __init__(
        self,
        storage: ProjectStorage,
        coordinator: ResourceCoordinator,
        provider: LanguageModelProvider,
        settings: StoryboardSettings,
    ) -> None:
        self._storage = storage
        self._coordinator = coordinator
        self._provider = provider
        self._settings = StoryboardSettings.model_validate(settings)
        self._revisions = RevisionRepository(storage)

    async def regenerate(
        self,
        revision_id: str,
        shot_id: str,
        *,
        expected_content_sha256: str,
        instruction: str = "",
    ) -> RegenerationResult:
        options = self._settings
        instruction = normalize_text(instruction)
        if len(instruction) > 1000:
            raise CreativeValidationError("Regeneration instruction exceeds 1000 characters.")
        with self._coordinator.project_lock(self._storage.root):
            parent = self._revisions.read_revision(revision_id)
            if parent.metadata.content_sha256 != expected_content_sha256:
                raise ProtectedOutputError("The reviewed revision content hash does not match.")
            if not any(shot.shot_id == shot_id for shot in parent.storyboard.shots):
                raise CreativeValidationError("The selected shot does not exist.")
            brief, outline, allocation, screenplay, plan = self._revisions.read_inputs(
                parent.sources
            )
            execution = f"exec-{uuid4().hex}"
            budget = ExecutionBudget(
                execution_seconds=options.execution_deadline_seconds,
                cleanup_seconds=options.cleanup_budget_seconds,
            )
            async with open_model_session(
                self._coordinator,
                self._provider,
                options,
                budget,
                execution_id=execution,
            ) as session:
                stages = ProviderStageRunner(
                    session,
                    _FreshStageStore(StageRepository(self._storage)),
                    options,
                    execution_id=execution,
                )
                storyboard = await regenerate_visual_shot(
                    parent.storyboard,
                    OutlineStages(brief, outline, allocation),
                    ScreenplayStages(screenplay, plan),
                    shot_id,
                    instruction,
                    stages,
                )
            identical = content_sha256(storyboard) == parent.metadata.content_sha256
            record = f".storyboard/provenance/{execution}/regeneration.json"
            self._storage.publish_json(
                record,
                {
                    "schema_version": "1.0",
                    "source_revision_id": revision_id,
                    "shot_id": shot_id,
                    "identical_content": identical,
                },
            )
            child = self._revisions.publish_derived(
                parent,
                storyboard,
                origin=RevisionOrigin.SELECTIVELY_REGENERATED,
                additional_provenance=(
                    f".storyboard/provenance/{execution}/visual-{shot_id}.json",
                    record,
                ),
            )
            return RegenerationResult(child.metadata, identical)
