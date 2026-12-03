"""Read the approved speech source through Feature 002's verification boundary."""

from pathlib import Path

from ai_film_studio.speech_provider.application.requests import ApprovedSpeechSource
from ai_film_studio.speech_provider.domain.models import SpeechInputError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository


def read_approved_speech(
    project_root: Path, revision_id: str, expected_content_sha256: str
) -> ApprovedSpeechSource:
    """Read under the caller's project lock."""
    storage = ProjectStorage(project_root)
    revision = RevisionRepository(storage).read_revision(revision_id)
    if revision.metadata.content_sha256 != expected_content_sha256:
        raise SpeechInputError("Creative content hash mismatch.")
    approval = RevisionApproval(storage, ResourceCoordinator(None)).status(revision_id)
    if (
        approval is None
        or approval.revision_id != revision_id
        or approval.content_sha256 != expected_content_sha256
        or approval.episode_id != revision.storyboard.episode_id
    ):
        raise SpeechInputError("Matching explicit creative approval is required.")
    return ApprovedSpeechSource(
        revision_id, expected_content_sha256, approval.approval_id, revision.storyboard.shots
    )
