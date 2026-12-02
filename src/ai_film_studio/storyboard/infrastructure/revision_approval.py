"""Explicit immutable approval of an independently verified creative revision."""

import re
from datetime import UTC, datetime
from uuid import uuid4

from pydantic import ValidationError

from ai_film_studio.storyboard.domain.creative_storyboard import ApprovalRecord, CreativeRevision
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    PersistenceError,
    ProtectedOutputError,
)
from ai_film_studio.storyboard.domain.json_codec import normalize_text
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository


class RevisionApproval:
    """Read and publish approval records without involving a provider."""

    def __init__(self, storage: ProjectStorage, coordinator: ResourceCoordinator) -> None:
        self._storage = storage
        self._coordinator = coordinator
        self._revisions = RevisionRepository(storage)

    def status(self, revision_id: str) -> ApprovalRecord | None:
        revision = self._revisions.read_revision(revision_id)
        return self._find(revision.metadata)

    def approve(
        self, revision_id: str, *, expected_content_sha256: str, confirm: bool, note: str = ""
    ) -> ApprovalRecord:
        if confirm is not True:
            raise CreativeValidationError("Creative approval requires explicit confirmation.")
        normalized_note = normalize_text(note)
        if len(normalized_note) > 1000:
            raise CreativeValidationError("Reviewer note exceeds 1000 characters.")
        with self._coordinator.project_lock(self._storage.root):
            revision = self._revisions.read_revision(revision_id).metadata
            if revision.content_sha256 != expected_content_sha256:
                raise ProtectedOutputError("The reviewed revision content hash does not match.")
            existing = self._find(revision)
            if existing is not None:
                if normalized_note != existing.reviewer_note:
                    raise ProtectedOutputError(
                        "The existing immutable approval has another reviewer note."
                    )
                return existing
            approval = ApprovalRecord(
                schema_version="1.0",
                approval_id=f"approval-{uuid4().hex}",
                episode_id=revision.episode_id,
                revision_id=revision.revision_id,
                content_sha256=revision.content_sha256,
                approved_at=datetime.now(UTC),
                approval_method="explicit_user_confirmation",
                reviewer_note=normalized_note,
            )
            self._storage.publish_json(f"creative/approvals/{approval.approval_id}.json", approval)
            return approval

    def _find(self, revision: CreativeRevision) -> ApprovalRecord | None:
        directory = self._storage.resolve("creative/approvals")
        existing = None
        try:
            for path in directory.iterdir():
                if re.fullmatch(r"approval-[a-f0-9]{32}\.json", path.name) is None:
                    continue
                raw = self._storage.read_json(f"creative/approvals/{path.name}")
                if not isinstance(raw, dict):
                    raise PersistenceError("Approval record must be a JSON object.")
                if raw.get("revision_id") != revision.revision_id:
                    continue
                record = ApprovalRecord.model_validate(raw)
                if (
                    existing is not None
                    or record.approval_id + ".json" != path.name
                    or record.episode_id != revision.episode_id
                    or record.content_sha256 != revision.content_sha256
                ):
                    raise PersistenceError("Approval evidence is inconsistent with the revision.")
                existing = record
        except FileNotFoundError:
            if directory.exists():
                raise PersistenceError("Approval evidence disappeared during inspection.") from None
            return None
        except (OSError, ValidationError) as exc:
            raise PersistenceError("Could not verify immutable approval evidence.") from exc
        return existing
