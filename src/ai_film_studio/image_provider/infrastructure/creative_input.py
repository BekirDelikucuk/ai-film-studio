"""Reuse the shipped revision and approval verification boundary."""

from pathlib import Path

from ai_film_studio.image_provider.application.ports import VerifiedCreative
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ReferenceBinding
from ai_film_studio.image_provider.domain.reference import (
    MAX_REFERENCE_BYTES,
    ReferenceApprovalEvidence,
    verify_reference_bytes,
)
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository


class LocalCreativeInput:
    """Caller must hold the project lock across verification and dispatch."""

    def __init__(self, root: Path) -> None:
        storage = ProjectStorage(root)
        self.storage = storage
        self.revisions = RevisionRepository(storage)
        self.approvals = RevisionApproval(storage, ResourceCoordinator(None))

    def read(self, revision_id: str, expected_content_sha256: str) -> VerifiedCreative:
        revision = self.revisions.read_revision(revision_id)
        if revision.metadata.content_sha256 != expected_content_sha256:
            raise ImageProviderError("Creative content hash mismatch.")
        approval = self.approvals.status(revision_id)
        if approval is None:
            raise ImageProviderError("Creative approval is required.")
        if (
            approval.revision_id != revision_id
            or approval.content_sha256 != expected_content_sha256
            or approval.episode_id != revision.storyboard.episode_id
        ):
            raise ImageProviderError("Creative approval identity mismatch.")
        return VerifiedCreative(revision.storyboard, approval)

    def read_reference(self, binding: ReferenceBinding, approval_path: str) -> bytes:
        """Return verified bytes for later staging under the owned runtime."""
        approval = ReferenceApprovalEvidence.model_validate(self.storage.read_json(approval_path))
        path = self.storage.resolve(binding.path)
        if not path.is_file():
            raise ImageProviderError("Reference is not a regular local file.")
        with path.open("rb") as handle:
            data = handle.read(MAX_REFERENCE_BYTES + 1)
        verify_reference_bytes(binding, approval, data)
        return data
