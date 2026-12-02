"""Immutable creative revision publication and restart-safe recovery."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypeVar
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.application.creative_assembly import assemble_creative_storyboard
from ai_film_studio.storyboard.application.operational_records import (
    AcceptedStage,
    AcceptedStages,
    GenerationIdentity,
    JobId,
    PublicationIntent,
    RevisionSource,
    SourceManifest,
)
from ai_film_studio.storyboard.application.provider_ports import ExecutionId
from ai_film_studio.storyboard.domain.creative_storyboard import (
    CreativeRevision,
    CreativeStoryboard,
    RevisionId,
)
from ai_film_studio.storyboard.domain.enums import RevisionOrigin
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    PersistenceError,
    ProtectedOutputError,
)
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import SceneAllocation, ShotPlan, VisualEnrichment
from ai_film_studio.storyboard.domain.story_outline import StoryOutline
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.stage_repository import (
    StageEvidence,
    StageRepository,
    verify_stage_identity,
)

Document = TypeVar("Document", bound=StoryboardDocument)
_EXECUTION = TypeAdapter(ExecutionId)
_JOB = TypeAdapter(JobId)
_REVISION = TypeAdapter(RevisionId)
_MANUAL_EVIDENCE = re.compile(r"\.storyboard/narrative-edits/(edit-[a-f0-9]{32})/evidence\.json")
_IMMUTABLE_SOURCE = re.compile(
    r"\.storyboard/(?:jobs/job-[a-f0-9]{32}/episode-brief\.json"
    r"|stages/exec-[a-f0-9]{32}/[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?/content\.json"
    r"|narrative-edits/edit-[a-f0-9]{32}/(?:story-outline|scene-allocation|screenplay|shot-plan)\.json)"
)


@dataclass(frozen=True, slots=True)
class PublishedRevision:
    """Independently validated immutable content and source bindings."""

    metadata: CreativeRevision
    storyboard: CreativeStoryboard
    sources: SourceManifest


def _intent_reference(execution_id: str) -> str:
    return (
        f".storyboard/executions/{_EXECUTION.validate_python(execution_id)}/publication-intent.json"
    )


def _revision_directory(revision_id: str) -> str:
    return f"creative/revisions/{_REVISION.validate_python(revision_id)}"


class RevisionRepository:
    """Reserve a revision identity before publication and reconcile interruptions."""

    def __init__(self, storage: ProjectStorage) -> None:
        self._storage = storage

    def _read(self, reference: str, model_type: type[Document]) -> Document:
        try:
            return model_type.model_validate(self._storage.read_json(reference))
        except ValidationError as exc:
            raise PersistenceError(f"Invalid revision evidence: {reference}") from exc

    def read_intent(self, execution_id: str) -> PublicationIntent:
        result = self._read(_intent_reference(execution_id), PublicationIntent)
        if result.execution_id != execution_id:
            raise PersistenceError("Publication intent references a different execution.")
        return result

    def reserve(
        self,
        job_id: str,
        execution_id: str,
        *,
        content_sha256: str,
        source_manifest_sha256: str,
        revision_id: str | None = None,
    ) -> PublicationIntent:
        """Reserve one exact content/source pair, keeping any compatible prior reservation."""
        _JOB.validate_python(job_id)
        try:
            previous = self.read_intent(execution_id)
        except FileNotFoundError:
            now = datetime.now(UTC)
            reserved = PublicationIntent(
                schema_version="1.0",
                job_id=job_id,
                execution_id=execution_id,
                revision_id=revision_id or f"rev-{uuid4().hex}",
                content_sha256=content_sha256,
                source_manifest_sha256=source_manifest_sha256,
                status="reserved",
                created_at=now,
                updated_at=now,
            )
            self._storage.publish_json(_intent_reference(execution_id), reserved)
            return reserved
        if (
            previous.job_id != job_id
            or previous.content_sha256 != content_sha256
            or previous.source_manifest_sha256 != source_manifest_sha256
            or (revision_id is not None and previous.revision_id != revision_id)
        ):
            raise ProtectedOutputError("An incompatible publication intent already exists.")
        return previous

    def read_revision(self, revision_id: str) -> PublishedRevision:
        root = _revision_directory(revision_id)
        try:
            metadata = self._read(f"{root}/revision.json", CreativeRevision)
            storyboard = self._read(f"{root}/creative-storyboard.json", CreativeStoryboard)
            sources = self._read(f"{root}/sources.json", SourceManifest)
        except FileNotFoundError as exc:
            raise PersistenceError("The published creative revision is incomplete.") from exc
        if metadata.revision_id != revision_id:
            raise PersistenceError("Revision directory does not match its metadata.")
        self._verify(metadata, storyboard, sources)
        return PublishedRevision(metadata, storyboard, sources)

    def publish(
        self,
        intent: PublicationIntent,
        metadata: CreativeRevision,
        storyboard: CreativeStoryboard,
        sources: SourceManifest,
    ) -> PublishedRevision:
        """Publish the reserved immutable revision exactly once."""
        stored_intent = self.read_intent(intent.execution_id)
        self._check_intent(intent, stored_intent)
        self._check_binding(stored_intent, metadata)
        existing = self.recover_committed(stored_intent)
        if existing is not None:
            return existing
        self._verify(metadata, storyboard, sources)
        self._write_revision(metadata, storyboard, sources)
        self._finish(stored_intent)
        return PublishedRevision(metadata, storyboard, sources)

    def _write_revision(
        self, metadata: CreativeRevision, storyboard: CreativeStoryboard, sources: SourceManifest
    ) -> None:
        self._storage.publish_directory(
            _revision_directory(metadata.revision_id),
            {
                "revision.json": canonical_json(metadata),
                "creative-storyboard.json": canonical_json(storyboard),
                "sources.json": canonical_json(sources),
            },
        )

    def publish_prepared(
        self, metadata: CreativeRevision, storyboard: CreativeStoryboard, sources: SourceManifest
    ) -> None:
        """Verify and publish an already reserved revision directory."""
        self._verify(metadata, storyboard, sources)
        self._write_revision(metadata, storyboard, sources)

    def publish_derived(
        self,
        parent: PublishedRevision,
        storyboard: CreativeStoryboard,
        *,
        origin: RevisionOrigin,
        sources: tuple[RevisionSource, ...] | None = None,
        additional_provenance: tuple[str, ...] = (),
    ) -> PublishedRevision:
        """Publish a new unapproved edit or regeneration without mutating its parent."""
        if origin is RevisionOrigin.GENERATED:
            raise PersistenceError("A derived revision requires an edit or regeneration origin.")
        revision_id = f"rev-{uuid4().hex}"
        manifest = SourceManifest(
            schema_version="1.0",
            revision_id=revision_id,
            episode_id=storyboard.episode_id,
            sources=sources if sources is not None else parent.sources.sources,
        )
        metadata = CreativeRevision(
            schema_version="1.0",
            revision_id=revision_id,
            episode_id=storyboard.episode_id,
            parent_revision_id=parent.metadata.revision_id,
            content_sha256=content_sha256(storyboard),
            source_manifest_sha256=content_sha256(manifest),
            content_reference=f"{_revision_directory(revision_id)}/creative-storyboard.json",
            provenance_references=(*parent.metadata.provenance_references, *additional_provenance),
            origin=origin,
            created_at=datetime.now(UTC),
        )
        self._verify(metadata, storyboard, manifest)
        self._write_revision(metadata, storyboard, manifest)
        return PublishedRevision(metadata, storyboard, manifest)

    def read_inputs(
        self, sources: SourceManifest
    ) -> tuple[EpisodeBrief, StoryOutline, SceneAllocation, ScreenplayDraft, ShotPlan]:
        """Load the exact five immutable source documents bound to a revision."""
        brief, outline, allocation, screenplay, plan = sources.sources
        return (
            self._source(brief.document_reference, brief.content_sha256, EpisodeBrief),
            self._source(outline.document_reference, outline.content_sha256, StoryOutline),
            self._source(allocation.document_reference, allocation.content_sha256, SceneAllocation),
            self._source(screenplay.document_reference, screenplay.content_sha256, ScreenplayDraft),
            self._source(plan.document_reference, plan.content_sha256, ShotPlan),
        )

    def recover_committed(self, intent: PublicationIntent) -> PublishedRevision | None:
        """Reuse a complete committed directory after an interrupted intent update."""
        stored = self.read_intent(intent.execution_id)
        self._check_intent(intent, stored)
        destination = self._storage.resolve(_revision_directory(stored.revision_id))
        if not destination.exists():
            if stored.status == "published":
                raise PersistenceError("Recorded published revision is missing.")
            return None
        try:
            published = self.read_revision(stored.revision_id)
            self._check_binding(stored, published.metadata)
        except PersistenceError as exc:
            raise ProtectedOutputError(
                "Reserved revision destination contains conflicting evidence."
            ) from exc
        self._finish(stored)
        return published

    @staticmethod
    def _check_intent(supplied: PublicationIntent, stored: PublicationIntent) -> None:
        if (
            supplied.job_id,
            supplied.execution_id,
            supplied.revision_id,
            supplied.content_sha256,
            supplied.source_manifest_sha256,
        ) != (
            stored.job_id,
            stored.execution_id,
            stored.revision_id,
            stored.content_sha256,
            stored.source_manifest_sha256,
        ):
            raise ProtectedOutputError("Supplied publication intent differs from stored evidence.")

    @staticmethod
    def _check_binding(intent: PublicationIntent, metadata: CreativeRevision) -> None:
        if (
            metadata.revision_id != intent.revision_id
            or metadata.content_sha256 != intent.content_sha256
            or metadata.source_manifest_sha256 != intent.source_manifest_sha256
        ):
            raise ProtectedOutputError("Revision does not match its reserved publication identity.")

    def _finish(self, intent: PublicationIntent) -> None:
        if intent.status == "published":
            return
        updated = PublicationIntent.model_validate(
            {
                **intent.model_dump(),
                "status": "published",
                "updated_at": datetime.now(UTC),
            }
        )
        self._storage.replace_json(_intent_reference(intent.execution_id), updated)

    def _source(self, reference: str, digest: str, model_type: type[Document]) -> Document:
        if _IMMUTABLE_SOURCE.fullmatch(reference) is None:
            raise PersistenceError(
                "Revision source does not reference an immutable source location."
            )
        try:
            result = self._read(reference, model_type)
        except FileNotFoundError as exc:
            raise PersistenceError("An immutable revision source is missing.") from exc
        if content_sha256(result) != digest:
            raise PersistenceError("Revision source content does not match its recorded hash.")
        return result

    def _verify(
        self, metadata: CreativeRevision, storyboard: CreativeStoryboard, sources: SourceManifest
    ) -> None:
        if (
            metadata.episode_id != storyboard.episode_id
            or metadata.episode_id != sources.episode_id
            or metadata.revision_id != sources.revision_id
            or metadata.content_reference
            != f"{_revision_directory(metadata.revision_id)}/creative-storyboard.json"
            or metadata.content_sha256 != content_sha256(storyboard)
            or metadata.source_manifest_sha256 != content_sha256(sources)
        ):
            raise PersistenceError(
                "Revision metadata, creative content and source manifest disagree."
            )
        brief, outline, _, screenplay, plan = sources.sources
        try:
            assembled = assemble_creative_storyboard(
                *self.read_inputs(sources),
                tuple(
                    VisualEnrichment(
                        shot_id=shot.shot_id,
                        camera_motion=shot.camera_motion,
                        composition=shot.composition,
                        visual_prompt=shot.visual_prompt,
                    )
                    for shot in storyboard.shots
                ),
                brief_content_sha256=brief.content_sha256,
                outline_content_sha256=outline.content_sha256,
                screenplay_content_sha256=screenplay.content_sha256,
                shot_plan_content_sha256=plan.content_sha256,
            )
        except CreativeValidationError as exc:
            raise PersistenceError(
                "Creative revision conflicts with its verified sources."
            ) from exc
        if assembled != storyboard:
            raise PersistenceError("Creative content does not match its authoritative sources.")
        self._verify_manual_evidence(metadata, sources)

    def _verify_manual_evidence(self, metadata: CreativeRevision, sources: SourceManifest) -> None:
        from ai_film_studio.storyboard.application.narrative_edit import (
            NarrativeEditEvidence,
            NarrativeEditIntent,
            NarrativeEditRequest,
        )

        manual_sources = {
            entry.document_reference
            for entry in sources.sources
            if entry.document_reference.startswith(".storyboard/narrative-edits/")
        }
        verified_sources: set[str] = set()
        for reference in metadata.provenance_references:
            match = _MANUAL_EVIDENCE.fullmatch(reference)
            if match is None:
                continue
            root = reference.rsplit("/", 1)[0]
            try:
                evidence = self._read(reference, NarrativeEditEvidence)
                intent = self._read(f"{root}/intent.json", NarrativeEditIntent)
                request = self._read(f"{root}/request.json", NarrativeEditRequest)
            except FileNotFoundError as exc:
                raise PersistenceError("Narrative edit evidence is incomplete.") from exc
            if (
                evidence.operation_id != match[1]
                or intent.operation_id != match[1]
                or content_sha256(evidence) != intent.evidence_sha256
                or content_sha256(request) != intent.request_sha256
                or evidence.model_dump(
                    include={
                        "parent_revision_id",
                        "parent_content_sha256",
                        "child_revision_id",
                        "request_sha256",
                        "content_sha256",
                        "source_manifest_sha256",
                        "created_at",
                    }
                )
                != intent.model_dump(
                    include={
                        "parent_revision_id",
                        "parent_content_sha256",
                        "child_revision_id",
                        "request_sha256",
                        "content_sha256",
                        "source_manifest_sha256",
                        "created_at",
                    }
                )
            ):
                raise PersistenceError("Narrative edit evidence does not match its operation.")
            if evidence.child_revision_id == metadata.revision_id and (
                evidence.parent_revision_id != metadata.parent_revision_id
                or evidence.content_sha256 != metadata.content_sha256
                or evidence.source_manifest_sha256 != metadata.source_manifest_sha256
                or evidence.created_at != metadata.created_at
                or evidence.current_sources != sources.sources
                or metadata.origin is not RevisionOrigin.MANUALLY_EDITED
            ):
                raise PersistenceError("Narrative edit evidence does not match its revision.")
            verified_sources.update(
                entry.document_reference
                for entry in evidence.current_sources
                if entry.document_reference.startswith(f"{root}/") and entry in sources.sources
            )
        if not manual_sources <= verified_sources:
            raise PersistenceError("Manual revision sources lack matching authorship evidence.")


class AcceptedStageIndex:
    """Persist cross-execution bindings separately from job progress summaries."""

    def __init__(self, storage: ProjectStorage, stages: StageRepository) -> None:
        self._storage = storage
        self._stages = stages

    @staticmethod
    def _reference(execution_id: str) -> str:
        execution = _EXECUTION.validate_python(execution_id)
        return f".storyboard/executions/{execution}/accepted-stages.json"

    def read(self, execution_id: str) -> AcceptedStages:
        try:
            index = AcceptedStages.model_validate(
                self._storage.read_json(self._reference(execution_id))
            )
        except FileNotFoundError:
            return AcceptedStages(schema_version="1.0", execution_id=execution_id, stages=())
        except ValidationError as exc:
            raise PersistenceError("Accepted stage index is invalid.") from exc
        if index.execution_id != execution_id:
            raise PersistenceError("Accepted stage index belongs to a different execution.")
        return index

    def recover(
        self,
        execution_id: str,
        stage_id: str,
        identity: GenerationIdentity,
        model_type: type[Document],
    ) -> StageEvidence[Document] | None:
        """Read a compatible accepted stage in its original execution scope."""
        prior = next(
            (item for item in self.read(execution_id).stages if item.stage_id == stage_id), None
        )
        if prior is None or prior.generation_key_sha256 != identity.generation_key():
            return None
        evidence = self._stages.read_evidence(prior, identity.stage_kind, model_type)
        verify_stage_identity(identity, evidence)
        return evidence

    def record(
        self,
        execution_id: str,
        stage: AcceptedStage,
        identity: GenerationIdentity,
        model_type: type[Document],
    ) -> AcceptedStages:
        """Record verified stage evidence before publishing execution progress."""
        evidence = self._stages.read_evidence(stage, identity.stage_kind, model_type)
        verify_stage_identity(identity, evidence)
        index = self.read(execution_id)
        prior = next((item for item in index.stages if item.stage_id == stage.stage_id), None)
        if prior == stage:
            return index
        if prior is not None:
            raise ProtectedOutputError("An accepted stage identity is already bound.")
        updated = AcceptedStages(
            schema_version="1.0",
            execution_id=execution_id,
            stages=(*index.stages, stage),
        )
        self._storage.replace_json(self._reference(execution_id), updated)
        return updated
