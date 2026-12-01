"""Sequential local film render orchestration."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from time import perf_counter
from uuid import uuid4

from ai_film_studio.application.ports import (
    ArtifactCache,
    AudioComposer,
    AudioValidator,
    CompleteShotRenderer,
    FinalMediaComposer,
    ImageValidator,
    JobManifestRepository,
    PathResolver,
    VideoComposer,
)
from ai_film_studio.application.recovery import RecoveryReconciler
from ai_film_studio.application.render_dependencies import (
    JobArtifactRegistrar,
    OutputPublisher,
    RenderIdentity,
    RenderIdentityFactory,
    RenderWorkspace,
    RenderWorkspaceFactory,
)
from ai_film_studio.application.validator import (
    StoryboardValidator,
    ValidatedShot,
)
from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import (
    OutputCommittedError,
    ProcessCancelledError,
    RenderError,
)
from ai_film_studio.domain.progress import (
    ProgressKind,
    RenderProgress,
)
from ai_film_studio.domain.render_job import (
    RenderArtifact,
    RenderJob,
)
from ai_film_studio.domain.render_request import (
    RenderRequest,
    RenderResult,
)

_LOGGER = logging.getLogger(__name__)

ProgressObserver = Callable[[RenderProgress], None]

MAX_PCM_BYTES = (2**32 - 1) - 4096
PCM_BYTES_PER_VIDEO_FRAME = 8000
MAX_SHOTS = 999999


@dataclass(slots=True)
class _Attempt:
    """Mutable private orchestration state."""

    request: RenderRequest
    job: RenderJob
    observer: ProgressObserver | None
    cache_hits: int = 0
    rendered_shots: int = 0
    current_shot_id: str | None = None
    workspace: RenderWorkspace | None = None
    published_path: Path | None = None


class RenderService:
    """Produce a verified local MP4 from a storyboard."""

    def __init__(
        self,
        *,
        path_resolver: PathResolver,
        output_publisher: OutputPublisher,
        storyboard_validator: StoryboardValidator,
        image_validator: ImageValidator,
        audio_validator: AudioValidator,
        identity_factory: RenderIdentityFactory,
        workspace_factory: RenderWorkspaceFactory,
        manifest_repository: JobManifestRepository,
        artifact_cache: ArtifactCache,
        artifact_registrar: JobArtifactRegistrar,
        shot_renderer: CompleteShotRenderer,
        video_composer: VideoComposer,
        audio_composer: AudioComposer,
        final_composer: FinalMediaComposer,
    ) -> None:
        self._paths = path_resolver
        self._publisher = output_publisher
        self._validator = storyboard_validator
        self._image_validator = image_validator
        self._audio_validator = audio_validator
        self._identities = identity_factory
        self._workspaces = workspace_factory
        self._manifests = manifest_repository
        self._cache = artifact_cache
        self._registrar = artifact_registrar
        self._renderer = shot_renderer
        self._video = video_composer
        self._audio = audio_composer
        self._final = final_composer

    @staticmethod
    def _check_cancelled(
        cancel_event: Event | None,
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise ProcessCancelledError("Film rendering cancelled.")

    @staticmethod
    def _timestamp(job: RenderJob) -> datetime:
        return max(datetime.now(UTC), job.updated_at)

    @staticmethod
    def _emit(
        attempt: _Attempt,
        kind: ProgressKind,
        *,
        shot_id: str | None = None,
        message: str | None = None,
    ) -> None:
        if attempt.observer is None:
            return

        try:
            event = RenderProgress(
                job_id=attempt.job.job_id,
                status=attempt.job.status,
                kind=kind,
                total_shots=attempt.request.total_shots,
                total_frames=attempt.request.total_frames,
                completed_shots=attempt.job.completed_shot_count,
                completed_frames=attempt.job.completed_frame_count,
                cache_hits=attempt.cache_hits,
                rendered_shots=attempt.rendered_shots,
                shot_id=shot_id,
                message=message,
            )

            attempt.observer(event)

        except Exception:
            _LOGGER.exception(
                "Render progress notification failed for job %s",
                attempt.job.job_id,
            )

    def _transition(
        self,
        attempt: _Attempt,
        status: RenderStatus,
        *,
        cancel_event: Event | None = None,
        message: str | None = None,
        failed_shot_id: str | None = None,
    ) -> None:
        updated = attempt.job.transition(
            status,
            updated_at=self._timestamp(attempt.job),
            error_message=message,
            failed_shot_id=failed_shot_id,
        )

        self._manifests.update(
            attempt.job,
            updated,
            cancel_event=cancel_event,
        )

        attempt.job = updated

        self._emit(
            attempt,
            ProgressKind.STATE_CHANGED,
            message=message,
        )

    @staticmethod
    def _validate_budget(request: RenderRequest) -> None:
        if request.total_shots > MAX_SHOTS:
            raise RenderError("Storyboard exceeds supported shot count.")

        if request.total_frames * PCM_BYTES_PER_VIDEO_FRAME > MAX_PCM_BYTES:
            raise RenderError("Storyboard exceeds supported PCM WAV size.")

    def _record_artifact(
        self,
        attempt: _Attempt,
        artifact: RenderArtifact,
        *,
        reused: bool,
        cancel_event: Event | None,
    ) -> None:
        updated = attempt.job.record_artifact(
            artifact,
            updated_at=self._timestamp(attempt.job),
        )

        self._manifests.update(
            attempt.job,
            updated,
            cancel_event=cancel_event,
        )

        attempt.job = updated

        if reused:
            attempt.cache_hits += 1
            kind = ProgressKind.SHOT_REUSED

        else:
            attempt.rendered_shots += 1
            kind = ProgressKind.SHOT_RENDERED

        self._emit(
            attempt,
            kind,
            shot_id=artifact.shot_id,
        )

    @staticmethod
    def _require_key(
        identity: RenderIdentity,
        shot: ValidatedShot,
        expected_key: str,
        *,
        request: RenderRequest,
        cancel_event: Event | None,
    ) -> None:
        actual = identity.shot_key(
            shot,
            profile=request.profile,
            cancel_event=cancel_event,
        )

        if actual != expected_key:
            raise RenderError(
                f"Source identity changed for shot "
                f"'{shot.shot.shot_id}'. "
                "Retry rendering with stable source assets."
            )

    @staticmethod
    def _validate_artifact(
        artifact: RenderArtifact,
        shot: ValidatedShot,
        expected_key: str,
        identity: RenderIdentity,
    ) -> RenderArtifact:
        artifact = RenderArtifact.model_validate(artifact)

        if (
            artifact.shot_id != shot.shot.shot_id
            or artifact.cache_key != expected_key
            or artifact.frame_count != shot.shot.frame_count
            or artifact.renderer_version != identity.renderer_version
            or artifact.ffmpeg_version != identity.ffmpeg_version
        ):
            raise RenderError(f"Artifact identity mismatch for shot '{shot.shot.shot_id}'.")

        artifact_path = Path(artifact.file_path)

        if not artifact_path.is_absolute() or artifact_path.suffix.lower() != ".mkv":
            raise RenderError("Artifact provider returned an invalid media path.")

        return artifact

    def _render_shot(
        self,
        *,
        attempt: _Attempt,
        workspace: RenderWorkspace,
        identity: RenderIdentity,
        shot: ValidatedShot,
        index: int,
        expected_key: str,
        cancel_event: Event | None,
    ) -> RenderArtifact:
        request = attempt.request

        self._require_key(
            identity,
            shot,
            expected_key,
            request=request,
            cancel_event=cancel_event,
        )

        snapshot = workspace.snapshot(
            shot,
            index=index,
            cancel_event=cancel_event,
        )

        self._image_validator.validate(snapshot.image_path)

        if snapshot.audio_path is not None:
            self._audio_validator.validate(
                snapshot.audio_path,
                duration_frames=shot.shot.frame_count,
            )

        self._require_key(
            identity,
            snapshot,
            expected_key,
            request=request,
            cancel_event=cancel_event,
        )

        identity.verify_tools(cancel_event=cancel_event)

        destination = workspace.artifact_path(index)

        rendered = self._renderer.render(
            shot.shot,
            snapshot.image_path,
            snapshot.audio_path,
            destination,
            profile=request.profile,
            cancel_event=cancel_event,
        )

        if rendered != destination:
            raise RenderError("Shot renderer returned an unexpected destination.")

        self._require_key(
            identity,
            snapshot,
            expected_key,
            request=request,
            cancel_event=cancel_event,
        )

        self._require_key(
            identity,
            shot,
            expected_key,
            request=request,
            cancel_event=cancel_event,
        )

        identity.verify_tools(cancel_event=cancel_event)

        self._check_cancelled(cancel_event)

        if request.use_cache:
            artifact = self._cache.store(
                rendered,
                expected_key,
                shot_id=shot.shot.shot_id,
                expected_frames=shot.shot.frame_count,
                profile=request.profile,
                renderer_version=identity.renderer_version,
                ffmpeg_version=identity.ffmpeg_version,
                cancel_event=cancel_event,
            )

        else:
            artifact = self._registrar.register(
                rendered,
                shot_id=shot.shot.shot_id,
                cache_key=expected_key,
                expected_frames=shot.shot.frame_count,
                profile=request.profile,
                renderer_version=identity.renderer_version,
                ffmpeg_version=identity.ffmpeg_version,
                cancel_event=cancel_event,
            )

        return self._validate_artifact(
            artifact,
            shot,
            expected_key,
            identity,
        )

    def _record_failure(
        self,
        attempt: _Attempt,
        error: Exception,
    ) -> None:
        if attempt.job.is_terminal:
            return

        cancelled = isinstance(error, ProcessCancelledError)

        status = RenderStatus.CANCELLED if cancelled else RenderStatus.FAILED

        message = (str(error).strip() or type(error).__name__)[:8192]

        failed_shot_id = None

        if (
            not cancelled
            and attempt.current_shot_id is not None
            and attempt.current_shot_id not in attempt.job.completed_shots
        ):
            failed_shot_id = attempt.current_shot_id

        try:
            self._transition(
                attempt,
                status,
                message=message,
                failed_shot_id=failed_shot_id,
                cancel_event=None,
            )

        except Exception:
            _LOGGER.exception(
                "Could not persist terminal state for job %s",
                attempt.job.job_id,
            )

    def render(
        self,
        request: RenderRequest,
        *,
        observer: ProgressObserver | None = None,
        cancel_event: Event | None = None,
    ) -> RenderResult:
        started = perf_counter()

        request = RenderRequest.model_validate(request)

        self._check_cancelled(cancel_event)
        self._validate_budget(request)

        target = self._publisher.prepare(
            self._paths.resolve_output(request.output_path),
            overwrite=request.overwrite,
            cancel_event=cancel_event,
        )

        identity = self._identities.create(cancel_event=cancel_event)

        digest = identity.storyboard_digest(request.storyboard)

        previous_job = None

        if request.previous_job_id is not None:
            previous_job = self._manifests.load(
                request.previous_job_id,
                cancel_event=cancel_event,
            )

            if previous_job is None:
                raise RenderError("Requested previous job does not exist.")

            if previous_job.storyboard_id != request.storyboard.storyboard_id:
                raise RenderError("Previous job belongs to another storyboard.")

        now = datetime.now(UTC)

        job = RenderJob(
            schema_version="1.0",
            job_id=f"job-{uuid4().hex}",
            storyboard_id=request.storyboard.storyboard_id,
            storyboard_hash=digest,
            status=RenderStatus.PENDING,
            created_at=now,
            updated_at=now,
            output_path=str(target),
        )

        self._manifests.create(
            job,
            cancel_event=cancel_event,
        )

        attempt = _Attempt(
            request=request,
            job=job,
            observer=observer,
        )

        try:
            self._emit(
                attempt,
                ProgressKind.STATE_CHANGED,
            )

            self._transition(
                attempt,
                RenderStatus.VALIDATING,
                cancel_event=cancel_event,
            )

            validated = self._validator.validate(request.storyboard)

            self._check_cancelled(cancel_event)

            if (
                validated.storyboard != request.storyboard
                or tuple(item.shot for item in validated.shots) != request.storyboard.shots
            ):
                raise RenderError("Validated storyboard does not match render request.")

            keys = {}

            for shot in validated.shots:
                self._check_cancelled(cancel_event)

                keys[shot.shot.shot_id] = identity.shot_key(
                    shot,
                    profile=request.profile,
                    cancel_event=cancel_event,
                )

            workspace = self._workspaces.create(job.job_id)

            attempt.workspace = workspace

            self._transition(
                attempt,
                RenderStatus.RENDERING,
                cancel_event=cancel_event,
            )

            reusable: dict[str, RenderArtifact] = {}

            if request.use_cache:
                recovery = RecoveryReconciler(self._cache).reconcile(
                    request.storyboard,
                    storyboard_hash=digest,
                    cache_keys=keys,
                    profile=request.profile,
                    renderer_version=identity.renderer_version,
                    ffmpeg_version=identity.ffmpeg_version,
                    previous_job=previous_job,
                    cancel_event=cancel_event,
                )

                reusable = {artifact.shot_id: artifact for artifact in recovery.reusable_artifacts}

            completed_keys: set[str] = set()

            for index, shot in enumerate(validated.shots, 1):
                self._check_cancelled(cancel_event)

                shot_id = shot.shot.shot_id
                expected_key = keys[shot_id]

                attempt.current_shot_id = shot_id

                self._emit(
                    attempt,
                    ProgressKind.SHOT_STARTED,
                    shot_id=shot_id,
                )

                self._require_key(
                    identity,
                    shot,
                    expected_key,
                    request=request,
                    cancel_event=cancel_event,
                )

                artifact = reusable.get(shot_id)

                # Earlier shots can populate a previously missing
                # shared content identity in the same attempt.
                if request.use_cache and artifact is None and expected_key in completed_keys:
                    artifact = self._cache.lookup(
                        expected_key,
                        shot_id=shot_id,
                        expected_frames=shot.shot.frame_count,
                        profile=request.profile,
                        renderer_version=identity.renderer_version,
                        ffmpeg_version=identity.ffmpeg_version,
                        cancel_event=cancel_event,
                    )

                reused = artifact is not None

                if artifact is None:
                    artifact = self._render_shot(
                        attempt=attempt,
                        workspace=workspace,
                        identity=identity,
                        shot=shot,
                        index=index,
                        expected_key=expected_key,
                        cancel_event=cancel_event,
                    )

                artifact = self._validate_artifact(
                    artifact,
                    shot,
                    expected_key,
                    identity,
                )

                self._record_artifact(
                    attempt,
                    artifact,
                    reused=reused,
                    cancel_event=cancel_event,
                )

                completed_keys.add(expected_key)

                attempt.current_shot_id = None

            if (
                attempt.job.completed_shots
                != tuple(shot.shot_id for shot in request.storyboard.shots)
                or attempt.job.completed_frame_count != request.total_frames
            ):
                raise RenderError("Completed artifacts do not cover the storyboard.")

            # Reject changes observed after earlier shots completed.
            for shot in validated.shots:
                self._require_key(
                    identity,
                    shot,
                    keys[shot.shot.shot_id],
                    request=request,
                    cancel_event=cancel_event,
                )

            identity.verify_tools(cancel_event=cancel_event)

            self._transition(
                attempt,
                RenderStatus.COMPOSING,
                cancel_event=cancel_event,
            )

            clips = tuple(
                CompositionClip(
                    path=Path(artifact.file_path),
                    frame_count=artifact.frame_count,
                )
                for artifact in attempt.job.artifacts
            )

            video_path = self._video.compose(
                clips,
                workspace.video_path,
                profile=request.profile,
                cancel_event=cancel_event,
            )

            self._check_cancelled(cancel_event)

            audio_path = self._audio.compose(
                clips,
                workspace.audio_path,
                profile=request.profile,
                cancel_event=cancel_event,
            )

            if video_path != workspace.video_path or audio_path != workspace.audio_path:
                raise RenderError("Composition provider returned an unexpected path.")

            identity.verify_tools(cancel_event=cancel_event)

            self._transition(
                attempt,
                RenderStatus.VERIFYING,
                cancel_event=cancel_event,
            )

            attempt.published_path = self._final.compose(
                video_path,
                audio_path,
                target,
                expected_frames=request.total_frames,
                profile=request.profile,
                overwrite=request.overwrite,
                cancel_event=cancel_event,
            )

            # Publication is irreversible.
            # Cancellation is no longer checked after this point.
            if attempt.published_path != target:
                raise RenderError("Final composer returned an unexpected destination.")

            self._emit(
                attempt,
                ProgressKind.OUTPUT_PUBLISHED,
                message=str(attempt.published_path),
            )

            self._transition(
                attempt,
                RenderStatus.COMPLETED,
                cancel_event=None,
            )

            return RenderResult(
                job=attempt.job,
                output_path=str(attempt.published_path),
                total_shots=request.total_shots,
                total_frames=request.total_frames,
                cache_hits=attempt.cache_hits,
                rendered_shots=attempt.rendered_shots,
                elapsed_seconds=perf_counter() - started,
            )

        except KeyboardInterrupt as exc:
            error = ProcessCancelledError("Film rendering interrupted by user.")

            if attempt.published_path is not None:
                raise OutputCommittedError(
                    job_id=attempt.job.job_id,
                    output_path=str(attempt.published_path),
                    persistence_error=error,
                ) from exc

            self._record_failure(attempt, error)

            raise error from exc

        except Exception as exc:
            if attempt.published_path is not None:
                raise OutputCommittedError(
                    job_id=attempt.job.job_id,
                    output_path=str(attempt.published_path),
                    persistence_error=exc,
                ) from exc

            self._record_failure(attempt, exc)

            raise

        finally:
            if attempt.workspace is not None:
                try:
                    attempt.workspace.cleanup()

                except Exception:
                    _LOGGER.exception(
                        "Workspace cleanup failed for job %s",
                        attempt.job.job_id,
                    )
