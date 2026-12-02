"""Persist and recover an inference-free narrative edit."""

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import TypeAdapter

from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.application.narrative_edit import (
    NarrativeEditEvidence,
    NarrativeEditIntent,
    NarrativeEditRequest,
    OperationId,
    rebuild_narrative,
)
from ai_film_studio.storyboard.application.operational_records import RevisionSource, SourceManifest
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeRevision
from ai_film_studio.storyboard.domain.enums import RevisionOrigin
from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository

_OPERATION_ID = TypeAdapter(OperationId)


class NarrativeEditor:
    """Reserve identities once and expose only a complete verified child."""

    def __init__(self, storage: ProjectStorage, coordinator: ResourceCoordinator) -> None:
        self._storage = storage
        self._coordinator = coordinator
        self._revisions = RevisionRepository(storage)

    def edit(
        self, revision_id: str, payload: object, *, expected_content_sha256: str, operation_id: str
    ) -> CreativeRevision:
        operation_id = _OPERATION_ID.validate_python(operation_id)
        request = NarrativeEditRequest.model_validate(payload)
        root = f".storyboard/narrative-edits/{operation_id}"
        intent_ref = f"{root}/intent.json"
        with self._coordinator.project_lock(self._storage.root):
            exists = self._storage.resolve(root).exists()
            prior = (
                NarrativeEditIntent.model_validate(self._storage.read_json(intent_ref))
                if exists
                else None
            )
            if prior is not None and (
                prior.operation_id != operation_id
                or prior.parent_revision_id != revision_id
                or prior.parent_content_sha256 != expected_content_sha256
                or prior.request_sha256 != content_sha256(request)
            ):
                raise ProtectedOutputError("The narrative edit operation has different inputs.")
            parent = self._revisions.read_revision(revision_id)
            if parent.metadata.content_sha256 != expected_content_sha256:
                raise ProtectedOutputError("The reviewed parent content hash does not match.")
            storyboard, documents = rebuild_narrative(
                request, parent.storyboard, self._revisions.read_inputs(parent.sources)
            )
            child_id = prior.child_revision_id if prior else f"rev-{uuid4().hex}"
            created = prior.created_at if prior else datetime.now(UTC)
            entries = []
            files = {"request.json": canonical_json(request)}
            for entry, document in zip(parent.sources.sources, documents, strict=True):
                digest = content_sha256(document)
                if digest != entry.content_sha256:
                    name = entry.kind.replace("_", "-") + ".json"
                    files[name] = canonical_json(document)
                    entry = RevisionSource(
                        kind=entry.kind, document_reference=f"{root}/{name}", content_sha256=digest
                    )
                entries.append(entry)
            manifest = SourceManifest(
                schema_version="1.0",
                episode_id=storyboard.episode_id,
                revision_id=child_id,
                sources=tuple(entries),
            )
            metadata = CreativeRevision(
                schema_version="1.0",
                episode_id=storyboard.episode_id,
                revision_id=child_id,
                parent_revision_id=revision_id,
                content_sha256=content_sha256(storyboard),
                source_manifest_sha256=content_sha256(manifest),
                content_reference=f"creative/revisions/{child_id}/creative-storyboard.json",
                provenance_references=(
                    *parent.metadata.provenance_references,
                    f"{root}/evidence.json",
                ),
                origin=RevisionOrigin.MANUALLY_EDITED,
                created_at=created,
            )
            evidence = NarrativeEditEvidence(
                schema_version="1.0",
                authorship="human",
                operation_id=operation_id,
                parent_revision_id=revision_id,
                parent_content_sha256=expected_content_sha256,
                child_revision_id=child_id,
                request_sha256=content_sha256(request),
                content_sha256=metadata.content_sha256,
                source_manifest_sha256=metadata.source_manifest_sha256,
                created_at=created,
                previous_sources=parent.sources.sources,
                current_sources=manifest.sources,
            )
            intent = NarrativeEditIntent(
                schema_version="1.0",
                operation_id=operation_id,
                parent_revision_id=revision_id,
                parent_content_sha256=expected_content_sha256,
                request_sha256=evidence.request_sha256,
                child_revision_id=child_id,
                content_sha256=metadata.content_sha256,
                source_manifest_sha256=metadata.source_manifest_sha256,
                evidence_sha256=content_sha256(evidence),
                created_at=created,
                status=prior.status if prior else "reserved",
            )
            files["evidence.json"] = canonical_json(evidence)
            if prior is None:
                self._storage.publish_directory(
                    root, {**files, "intent.json": canonical_json(intent)}
                )
            elif prior != intent:
                raise ProtectedOutputError(
                    "The narrative edit reservation disagrees with its output."
                )
            for filename, expected in files.items():
                if self._storage.read_bytes(f"{root}/{filename}") != expected:
                    raise PersistenceError(
                        "Persisted narrative edit evidence disagrees with the operation."
                    )

            if self._storage.resolve(f"creative/revisions/{child_id}").exists():
                child = self._revisions.read_revision(child_id)
                if (child.metadata, child.storyboard, child.sources) != (
                    metadata,
                    storyboard,
                    manifest,
                ):
                    raise ProtectedOutputError(
                        "The reserved narrative revision contains conflicting evidence."
                    )
            elif intent.status == "published":
                raise PersistenceError("The published narrative revision is missing.")
            else:
                self._revisions.publish_prepared(metadata, storyboard, manifest)
            if intent.status == "reserved":
                try:
                    self._storage.replace_json(
                        intent_ref, intent.model_copy(update={"status": "published"})
                    )
                except PersistenceError as exc:
                    raise NarrativeEditCommitted(child_id, operation_id) from exc
            return metadata


class NarrativeEditCommitted(PersistenceError):
    """The child is visible and retry must finish operation bookkeeping."""

    def __init__(self, child_id: str, operation_id: str) -> None:
        super().__init__(
            f"Narrative revision {child_id} was committed. "
            f"Retry operation {operation_id} to finalize it."
        )
