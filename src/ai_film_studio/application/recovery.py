"""Reconcile current storyboard identities with verified artifacts."""

from collections.abc import Mapping
from threading import Event

from pydantic import ValidationError

from ai_film_studio.application.ports import ArtifactCache
from ai_film_studio.domain.errors import (
    ProcessCancelledError,
    RecoveryError,
)
from ai_film_studio.domain.models import (
    OutputProfile,
    Storyboard,
)
from ai_film_studio.domain.recovery import RecoveryState
from ai_film_studio.domain.render_job import (
    SHA256_PATTERN,
    RenderArtifact,
    RenderJob,
)


class RecoveryReconciler:
    """Recover reusable artifacts using current cache identities.

    The application supplies validated storyboard data,
    current cache keys and authorized cache access.
    """

    def __init__(
        self,
        cache: ArtifactCache,
    ) -> None:

        self._cache = cache

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:

        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Recovery reconciliation cancelled.")

    @staticmethod
    def _validate_digest(
        value: str,
    ) -> None:

        if not isinstance(value, str) or SHA256_PATTERN.fullmatch(value) is None:
            raise RecoveryError("Invalid recovery content identity.")

    @staticmethod
    def _validate_artifact(
        artifact: RenderArtifact,
        *,
        shot_id: str,
        cache_key: str,
        expected_frames: int,
        renderer_version: str,
        ffmpeg_version: str,
    ) -> RenderArtifact:

        if not isinstance(artifact, RenderArtifact):
            raise RecoveryError("Cache returned an invalid artifact type.")

        try:
            validated = RenderArtifact.model_validate(artifact)

        except ValidationError as exc:
            raise RecoveryError("Cache returned invalid artifact metadata.") from exc

        if (
            validated.shot_id != shot_id
            or validated.cache_key != cache_key
            or validated.frame_count != expected_frames
            or validated.renderer_version != renderer_version
            or validated.ffmpeg_version != ffmpeg_version
        ):
            raise RecoveryError(f"Cache artifact identity mismatch for shot: {shot_id}")

        return validated

    def reconcile(
        self,
        storyboard: Storyboard,
        *,
        storyboard_hash: str,
        cache_keys: Mapping[str, str],
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        previous_job: RenderJob | None = None,
        cancel_event: Event | None = None,
    ) -> RecoveryState:
        """Return current reusable artifacts and pending shot IDs.

        Historical artifact paths are never opened.
        Current cache identities are authoritative.
        """

        self._check_cancelled(cancel_event)

        if not isinstance(storyboard, Storyboard):
            raise RecoveryError("Expected a validated Storyboard.")

        if not isinstance(profile, OutputProfile):
            raise RecoveryError("Expected an OutputProfile.")

        try:
            storyboard = Storyboard.model_validate(storyboard.model_dump())

            profile = OutputProfile.model_validate(profile.model_dump())

            if previous_job is not None:
                if not isinstance(previous_job, RenderJob):
                    raise RecoveryError("Expected a previous RenderJob.")

                previous_job = RenderJob.model_validate(previous_job)

        except ValidationError as exc:
            raise RecoveryError("Invalid recovery domain input.") from exc

        self._validate_digest(storyboard_hash)

        for version in (
            renderer_version,
            ffmpeg_version,
        ):
            if not isinstance(version, str) or not version.strip():
                raise RecoveryError("Recovery version identity must not be blank.")

        if previous_job is not None and previous_job.storyboard_id != storyboard.storyboard_id:
            raise RecoveryError("Previous job belongs to another storyboard.")

        shot_ids = tuple(shot.shot_id for shot in storyboard.shots)

        if not isinstance(cache_keys, Mapping):
            raise RecoveryError("Expected a mapping of current cache keys.")

        keys = dict(cache_keys)

        if set(keys) != set(shot_ids):
            raise RecoveryError("Current cache keys do not match storyboard shots.")

        for key in keys.values():
            self._validate_digest(key)

        reusable: list[RenderArtifact] = []
        pending: list[str] = []

        for shot in storyboard.shots:
            self._check_cancelled(cancel_event)

            key = keys[shot.shot_id]

            artifact = self._cache.lookup(
                key,
                shot_id=shot.shot_id,
                expected_frames=shot.frame_count,
                profile=profile,
                renderer_version=renderer_version,
                ffmpeg_version=ffmpeg_version,
                cancel_event=cancel_event,
            )

            self._check_cancelled(cancel_event)

            if artifact is None:
                pending.append(shot.shot_id)

                continue

            reusable.append(
                self._validate_artifact(
                    artifact,
                    shot_id=shot.shot_id,
                    cache_key=key,
                    expected_frames=shot.frame_count,
                    renderer_version=renderer_version,
                    ffmpeg_version=ffmpeg_version,
                )
            )

        self._check_cancelled(cancel_event)

        return RecoveryState(
            previous_job_id=(previous_job.job_id if previous_job is not None else None),
            storyboard_id=storyboard.storyboard_id,
            storyboard_hash=storyboard_hash,
            shot_ids=shot_ids,
            reusable_artifacts=tuple(reusable),
            pending_shot_ids=tuple(pending),
        )
