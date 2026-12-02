"""Bind provider stage operations to an execution's durable repositories."""

from ai_film_studio.storyboard.application.operational_records import (
    AcceptedStage,
    GenerationAttempt,
    GenerationIdentity,
    GenerationProvenance,
)
from ai_film_studio.storyboard.application.visual_pipeline import (
    VISUAL_LEGACY_ALGORITHM,
    VISUAL_VERSIONED_ALGORITHM,
)
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import PersistenceError
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.generation_cache import GenerationCache
from ai_film_studio.storyboard.infrastructure.job_repository import JobRepository
from ai_film_studio.storyboard.infrastructure.revision_repository import AcceptedStageIndex
from ai_film_studio.storyboard.infrastructure.stage_repository import Document, StageRepository


class ExecutionStageStore:
    """Publish accepted evidence before making execution progress visible."""

    def __init__(
        self,
        stages: StageRepository,
        accepted: AcceptedStageIndex,
        jobs: JobRepository,
        cache: GenerationCache,
        *,
        execution_id: str,
        prior_execution_id: str | None = None,
        use_cache: bool = True,
    ) -> None:
        self._stages = stages
        self._accepted = accepted
        self._jobs = jobs
        self._cache = cache
        self._execution_id = execution_id
        self._prior_execution_id = prior_execution_id
        self._use_cache = use_cache

    def _publish_progress(
        self, stage: AcceptedStage, identity: GenerationIdentity, model_type: type[Document]
    ) -> None:
        self._accepted.record(self._execution_id, stage, identity, model_type)
        current = self._jobs.read_execution(self._execution_id)
        self._jobs.transition(self._execution_id, current.status, stage_id=stage.stage_id)

    def reuse(
        self, stage_id: str, identity: GenerationIdentity, model_type: type[Document]
    ) -> Document | None:
        for origin in (self._execution_id, self._prior_execution_id):
            if origin is None:
                continue
            evidence = self._accepted.recover(origin, stage_id, identity, model_type)
            matched_identity = identity
            if (
                evidence is None
                and self._prior_execution_id is not None
                and identity.stage_kind is StageKind.VISUAL_ENRICHMENT
                and identity.algorithm_version == VISUAL_VERSIONED_ALGORITHM
            ):
                matched_identity = identity.model_copy(
                    update={"algorithm_version": VISUAL_LEGACY_ALGORITHM}
                )
                evidence = self._accepted.recover(origin, stage_id, matched_identity, model_type)
            if evidence is not None:
                selected = next(
                    stage
                    for stage in self._accepted.read(origin).stages
                    if stage.stage_id == stage_id
                )
                self._publish_progress(selected, matched_identity, model_type)
                return evidence.content
        hit = self._cache.lookup(identity, model_type, enabled=self._use_cache)
        if hit is None or hit.artifact.stage_id != stage_id:
            return None
        source = hit.provenance.execution_id
        accepted = AcceptedStage(
            stage_id=stage_id,
            source_execution_id=source,
            artifact_reference=f".storyboard/stages/{source}/{stage_id}/stage-artifact.json",
            generation_key_sha256=hit.artifact.generation_key_sha256,
            content_sha256=hit.artifact.content_sha256,
        )
        self._publish_progress(accepted, identity, model_type)
        return hit.content

    def record_attempt(self, attempt: GenerationAttempt, *, diagnostic: bytes | None) -> None:
        if attempt.execution_id != self._execution_id:
            raise PersistenceError("Attempt does not belong to this execution.")
        self._stages.record_attempt(attempt, diagnostic=diagnostic)
        current = self._jobs.read_execution(self._execution_id)
        self._jobs.transition(
            self._execution_id,
            current.status,
            attempt_id=attempt.attempt_id,
        )

    def accept(
        self,
        identity: GenerationIdentity,
        content: StoryboardDocument,
        provenance: GenerationProvenance,
    ) -> None:
        if provenance.execution_id != self._execution_id:
            raise PersistenceError("Stage provenance does not belong to this execution.")
        stage = self._stages.publish_stage(identity.stage_kind, content, provenance)
        self._publish_progress(stage, identity, type(content))
        self._cache.store(identity, stage, type(content))
