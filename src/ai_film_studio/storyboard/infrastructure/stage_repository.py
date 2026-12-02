"""Immutable publication and independent verification of accepted stage evidence."""

from dataclasses import dataclass
from typing import Generic, TypeVar, cast

from pydantic import ValidationError

from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.application.operational_records import (
    AcceptedStage,
    GenerationAttempt,
    GenerationIdentity,
    GenerationProvenance,
    StageArtifact,
    is_provider_stage,
)
from ai_film_studio.storyboard.application.visual_pipeline import (
    VISUAL_LEGACY_ALGORITHM,
    VISUAL_VERSIONED_ALGORITHM,
    VersionedVisualGroup,
    VisualGroup,
)
from ai_film_studio.storyboard.domain.enums import AttemptOutcome, StageKind
from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

Document = TypeVar("Document", bound=StoryboardDocument)
_DIAGNOSTIC_LIMIT = 2048


@dataclass(frozen=True, slots=True)
class StageEvidence(Generic[Document]):
    """Validated content and all authoritative stage metadata."""

    content: Document
    artifact: StageArtifact
    provenance: GenerationProvenance
    attempt: GenerationAttempt | None


def _stage_references(execution_id: str, stage_id: str) -> tuple[str, str, str]:
    stage_root = f".storyboard/stages/{execution_id}/{stage_id}"
    return (
        f"{stage_root}/stage-artifact.json",
        f"{stage_root}/content.json",
        f".storyboard/provenance/{execution_id}/{stage_id}.json",
    )


class StageRepository:
    """Persist attempts and expose a stage only when all required records verify."""

    def __init__(self, storage: ProjectStorage) -> None:
        self._storage = storage

    def _publish(self, reference: str, payload: bytes) -> None:
        try:
            self._storage.publish_bytes(reference, payload)
        except ProtectedOutputError:
            if self._storage.read_bytes(reference) != payload:
                raise

    def _read(self, reference: str, model_type: type[Document]) -> Document:
        try:
            return model_type.model_validate(self._storage.read_json(reference))
        except (FileNotFoundError, ValidationError) as exc:
            raise PersistenceError(f"Missing or invalid stage evidence: {reference}") from exc

    def record_attempt(
        self, attempt: GenerationAttempt, *, diagnostic: bytes | None = None
    ) -> GenerationAttempt:
        """Publish bounded diagnostic bytes and their immutable attempt record."""
        attempt = GenerationAttempt.model_validate(attempt)
        if diagnostic is not None:
            reference = f".storyboard/attempts/{attempt.attempt_id}-diagnostic.bin"
            attempt = GenerationAttempt.model_validate(
                {
                    **attempt.model_dump(),
                    "diagnostic_reference": reference,
                    "diagnostic_truncated": (
                        attempt.diagnostic_truncated or len(diagnostic) > _DIAGNOSTIC_LIMIT
                    ),
                }
            )
            self._publish(reference, diagnostic[:_DIAGNOSTIC_LIMIT])
        elif attempt.diagnostic_reference is not None:
            raise PersistenceError("A diagnostic reference requires its bounded evidence bytes.")
        self._publish(f".storyboard/attempts/{attempt.attempt_id}.json", canonical_json(attempt))
        return attempt

    def _accepted_attempt(
        self, provenance: GenerationProvenance, kind: StageKind
    ) -> GenerationAttempt | None:
        identity = provenance.accepted_attempt_id
        if (identity is not None) != is_provider_stage(kind):
            raise PersistenceError("Attempt evidence does not match the stage generation mode.")
        if identity is None:
            return None
        attempt = self._read(f".storyboard/attempts/{identity}.json", GenerationAttempt)
        if (
            attempt.attempt_id != identity
            or attempt.execution_id != provenance.execution_id
            or attempt.stage_id != provenance.stage_id
            or attempt.outcome is not AttemptOutcome.ACCEPTED
            or attempt.effective_options != provenance.effective_options
        ):
            raise PersistenceError("Accepted attempt does not match stage provenance.")
        return attempt

    def publish_stage(
        self, kind: StageKind, content: StoryboardDocument, provenance: GenerationProvenance
    ) -> AcceptedStage:
        """Publish content and provenance before the complete stage manifest."""
        content = type(content).model_validate(content)
        provenance = GenerationProvenance.model_validate(provenance)
        if kind is StageKind.VISUAL_ENRICHMENT and (
            not isinstance(content, VersionedVisualGroup)
            or provenance.algorithm_version != VISUAL_VERSIONED_ALGORITHM
        ):
            raise PersistenceError("New visual stages require the versioned persistence envelope.")
        content_digest = content_sha256(content)
        if provenance.output_content_sha256 != content_digest:
            raise PersistenceError("Stage content does not match its provenance hash.")
        self._accepted_attempt(provenance, kind)
        manifest_ref, content_ref, provenance_ref = _stage_references(
            provenance.execution_id, provenance.stage_id
        )
        manifest = StageArtifact(
            schema_version="1.0",
            stage_id=provenance.stage_id,
            stage_kind=kind,
            generation_key_sha256=provenance.generation_key_sha256,
            content_sha256=content_digest,
            dependency_content_sha256=provenance.dependency_content_sha256,
            provenance_reference=provenance_ref,
            document_reference=content_ref,
            created_at=provenance.created_at,
        )
        self._publish(content_ref, canonical_json(content))
        self._publish(provenance_ref, canonical_json(provenance))
        self._publish(manifest_ref, canonical_json(manifest))
        return AcceptedStage(
            stage_id=provenance.stage_id,
            source_execution_id=provenance.execution_id,
            artifact_reference=manifest_ref,
            generation_key_sha256=provenance.generation_key_sha256,
            content_sha256=content_digest,
        )

    def read_stage(
        self, accepted: AcceptedStage, kind: StageKind, model_type: type[Document]
    ) -> Document:
        """Load only the independently validated content of a complete stage."""
        return self.read_evidence(accepted, kind, model_type).content

    def read_evidence(
        self, accepted: AcceptedStage, kind: StageKind, model_type: type[Document]
    ) -> StageEvidence[Document]:
        """Verify artifact scope, provenance, attempt and content identity before reuse."""
        accepted = AcceptedStage.model_validate(accepted)
        manifest_ref, content_ref, provenance_ref = _stage_references(
            accepted.source_execution_id, accepted.stage_id
        )
        if accepted.artifact_reference != manifest_ref:
            raise PersistenceError("Stage artifact reference is outside its originating execution.")
        artifact = self._read(manifest_ref, StageArtifact)
        if (
            artifact.stage_id != accepted.stage_id
            or artifact.stage_kind != kind
            or artifact.generation_key_sha256 != accepted.generation_key_sha256
            or artifact.content_sha256 != accepted.content_sha256
            or artifact.document_reference != content_ref
            or artifact.provenance_reference != provenance_ref
        ):
            raise PersistenceError("Stage manifest does not match the requested artifact.")
        provenance = self._read(provenance_ref, GenerationProvenance)
        if (
            provenance.stage_id != artifact.stage_id
            or provenance.execution_id != accepted.source_execution_id
            or provenance.generation_key_sha256 != artifact.generation_key_sha256
            or provenance.output_content_sha256 != artifact.content_sha256
            or provenance.dependency_content_sha256 != artifact.dependency_content_sha256
        ):
            raise PersistenceError("Stage provenance does not match the requested artifact.")
        attempt = self._accepted_attempt(provenance, kind)
        if kind is StageKind.VISUAL_ENRICHMENT:
            visual_type: type[VisualGroup]
            if provenance.algorithm_version == VISUAL_VERSIONED_ALGORITHM:
                visual_type = VersionedVisualGroup
            elif provenance.algorithm_version == VISUAL_LEGACY_ALGORITHM:
                visual_type = VisualGroup
            else:
                raise PersistenceError("Unsupported visual stage persistence algorithm.")
            if not issubclass(visual_type, model_type):
                raise PersistenceError("Visual stage envelope does not match the requested model.")
            content = cast(Document, self._read(content_ref, visual_type))
        else:
            content = self._read(content_ref, model_type)
        if content_sha256(content) != artifact.content_sha256:
            raise PersistenceError("Stage content hash does not match the manifest.")
        return StageEvidence(
            content=content, artifact=artifact, provenance=provenance, attempt=attempt
        )


def verify_stage_identity(identity: GenerationIdentity, evidence: StageEvidence[Document]) -> None:
    provenance = evidence.provenance
    if (
        provenance.generation_key_sha256 != identity.generation_key()
        or provenance.input_content_sha256 != identity.input_content_sha256
        or provenance.dependency_content_sha256 != identity.dependency_content_sha256
        or provenance.output_schema_version != identity.stage_schema_version
        or provenance.algorithm_version != identity.algorithm_version
        or provenance.provider_name != identity.provider_name
        or provenance.provider_version != identity.provider_version
        or provenance.model_digest != identity.model_digest
        or provenance.prompt_version != identity.prompt_version
    ):
        raise PersistenceError("Accepted stage provenance does not match the requested intent.")
