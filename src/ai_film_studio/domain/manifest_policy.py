"""Domain policy for authorized persistent job updates."""

from pydantic import ValidationError

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import ManifestConflictError
from ai_film_studio.domain.render_job import RenderJob


def validate_initial_job(job: RenderJob) -> None:
    """Require a new job to start in its initial pending state."""

    if job.status != RenderStatus.PENDING:
        raise ManifestConflictError("New manifests must start in pending state.")

    if job.created_at != job.updated_at:
        raise ManifestConflictError("Initial job timestamps must agree.")


def validate_job_update(
    previous: RenderJob,
    updated: RenderJob,
) -> None:
    """Accept exactly one authorized normal lifecycle operation.

    Recovery reconciliation does not mutate terminal job history.
    """

    if (
        previous.job_id != updated.job_id
        or previous.schema_version != updated.schema_version
        or previous.storyboard_id != updated.storyboard_id
        or previous.storyboard_hash != updated.storyboard_hash
        or previous.created_at != updated.created_at
        or previous.output_path != updated.output_path
    ):
        raise ManifestConflictError("Immutable job identity cannot change.")

    if updated.updated_at < previous.updated_at:
        raise ManifestConflictError("Manifest update timestamp moved backwards.")

    if previous.is_terminal:
        raise ManifestConflictError("Terminal job history cannot be modified.")

    try:
        if updated.status != previous.status:
            expected = previous.transition(
                updated.status,
                updated_at=updated.updated_at,
                error_message=updated.error_message,
                failed_shot_id=updated.failed_shot_id,
            )

        elif (
            previous.status == RenderStatus.RENDERING
            and len(updated.artifacts) == len(previous.artifacts) + 1
        ):
            expected = previous.record_artifact(
                updated.artifacts[-1],
                updated_at=updated.updated_at,
            )

        else:
            raise ManifestConflictError("Expected exactly one lifecycle operation.")

    except (ValueError, ValidationError) as exc:
        raise ManifestConflictError("Unauthorized manifest lifecycle update.") from exc

    if expected != updated:
        raise ManifestConflictError("Manifest update changes unauthorized state.")
