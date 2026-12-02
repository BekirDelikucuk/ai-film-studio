"""Project-scoped persistence for manual revision changes."""

from datetime import UTC, datetime
from uuid import uuid4

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.manual_edit import apply_manual_edit
from ai_film_studio.storyboard.application.operational_records import (
    GenerationProvenance,
    RevisionSource,
)
from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages
from ai_film_studio.storyboard.application.screenplay_pipeline import ScreenplayStages
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeRevision
from ai_film_studio.storyboard.domain.enums import RevisionOrigin, StageKind
from ai_film_studio.storyboard.domain.errors import ProtectedOutputError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository
from ai_film_studio.storyboard.infrastructure.stage_repository import StageRepository


class RevisionEditor:
    """Publish a verified manual child while holding the project write lock."""

    def __init__(self, storage: ProjectStorage, coordinator: ResourceCoordinator) -> None:
        self._storage = storage
        self._coordinator = coordinator
        self._revisions = RevisionRepository(storage)
        self._stages = StageRepository(storage)

    def edit(
        self, revision_id: str, input_document: object, *, expected_content_sha256: str
    ) -> CreativeRevision:
        with self._coordinator.project_lock(self._storage.root):
            parent = self._revisions.read_revision(revision_id)
            if parent.metadata.content_sha256 != expected_content_sha256:
                raise ProtectedOutputError("The reviewed revision content hash does not match.")
            brief, outline, allocation, screenplay, original_plan = self._revisions.read_inputs(
                parent.sources
            )
            storyboard, plan = apply_manual_edit(
                parent.storyboard,
                input_document,
                OutlineStages(brief, outline, allocation),
                ScreenplayStages(screenplay, original_plan),
            )
            sources = parent.sources.sources
            provenance: tuple[str, ...] = ()
            if plan != original_plan:
                execution_id = f"exec-{uuid4().hex}"
                digest = content_sha256(plan)
                evidence = GenerationProvenance(
                    schema_version="1.0",
                    stage_id="shot-plan",
                    execution_id=execution_id,
                    provider_name=None,
                    provider_version=None,
                    model_name=None,
                    model_digest=None,
                    prompt_version=None,
                    output_schema_version="1.0",
                    algorithm_version=plan.planner_version,
                    effective_options=None,
                    input_content_sha256=content_sha256(original_plan),
                    dependency_content_sha256=(content_sha256(brief), content_sha256(screenplay)),
                    generation_key_sha256=content_sha256({"manual_shot_plan": digest}),
                    output_content_sha256=digest,
                    accepted_attempt_id=None,
                    created_at=datetime.now(UTC),
                )
                accepted = self._stages.publish_stage(StageKind.SHOT_PLAN, plan, evidence)
                sources = (
                    *sources[:-1],
                    RevisionSource(
                        kind="shot_plan",
                        document_reference=accepted.artifact_reference.rsplit("/", 1)[0]
                        + "/content.json",
                        content_sha256=digest,
                    ),
                )
                provenance = (f".storyboard/provenance/{execution_id}/shot-plan.json",)
            return self._revisions.publish_derived(
                parent,
                storyboard,
                origin=RevisionOrigin.MANUALLY_EDITED,
                sources=sources,
                additional_provenance=provenance,
            ).metadata
