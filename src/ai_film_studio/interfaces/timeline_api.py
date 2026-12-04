"""Local HTTP routes for timeline editing and preview jobs."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from pydantic import Field, StringConstraints

from ai_film_studio.application.local_render_queue import (
    JobId,
    LocalRenderQueue,
    RenderBusyError,
    RenderSubmission,
    RenderTicket,
)
from ai_film_studio.config import ApplicationSettings
from ai_film_studio.domain.errors import FilmStudioError
from ai_film_studio.domain.render_request import RenderRequest, RenderResult
from ai_film_studio.image_provider.application.review import approve_candidate
from ai_film_studio.image_provider.application.service import generate_batch, resume_batch
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ImageApproval, ImageCandidate
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.storyboard.domain.errors import ResourceBusyError, StoryboardError
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256, StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    _mkdir,
    archive_shared_json,
    read_shared_json,
)
from ai_film_studio.timeline.models import (
    TimelineAudioOption,
    TimelineCreate,
    TimelineSave,
    TimelineVersion,
    TimelineView,
)
from ai_film_studio.timeline.preview import prepare_preview, storyboard_for
from ai_film_studio.timeline.service import TimelineConflict, TimelineService, file_sha256

DraftId = Annotated[str, StringConstraints(pattern=r"^timeline-[0-9a-f]{32}$")]


class PreviewRequest(StoryboardDocument):
    version_sha256: Sha256


class Regeneration(PreviewRequest):
    shot_id: SafeIdentifier
    operation_id: Annotated[str, StringConstraints(pattern=r"^timeline-image-[0-9a-f]{32}$")]
    seed: int = Field(default=783302, ge=0, le=2**64 - 1)


class SelectionApproval(PreviewRequest):
    candidate_id: SafeIdentifier
    image_sha256: Sha256
    confirm: Literal[True]


Regenerator = Callable[[TimelineVersion, Regeneration], ImageCandidate]


def _preview_receipt(project: ProjectStorage, ticket: RenderSubmission) -> object | None:
    folder = project.resolve(ticket.storyboard).parent
    return read_shared_json(folder, f"preview-{Path(ticket.output).stem}.json")


def can_recover_render(project: ProjectStorage, ticket: RenderTicket) -> bool:
    if not ticket.request.storyboard.startswith("assets/.timeline-previews/"):
        return True
    try:
        return _preview_receipt(project, ticket.request) is not None
    except (OSError, StoryboardError):
        return False


def mount_timelines(
    app: FastAPI,
    service: TimelineService,
    settings: ApplicationSettings,
    get_queue: Callable[[], LocalRenderQueue],
    image_profile: str | None,
    regenerator: Regenerator | None,
) -> None:
    from ai_film_studio.interfaces.local_api import ApiError

    project = service.project
    store = CandidateStore(project.root)

    @contextmanager
    def operation() -> Iterator[None]:
        try:
            yield
        except FileNotFoundError:
            raise ApiError(
                404, "timeline_missing", "The timeline or its requested artifact was not found."
            ) from None
        except (TimelineConflict, RenderBusyError, ResourceBusyError):
            raise ApiError(
                409, "timeline_conflict", "The timeline changed or the local worker is busy."
            ) from None
        except (ValueError, FilmStudioError, StoryboardError, ImageProviderError, OSError):
            raise ApiError(
                422,
                "invalid_timeline",
                "The timeline, assets or local operation could not be verified.",
            ) from None

    @app.post("/v1/timelines", status_code=201)
    def create(request: TimelineCreate) -> TimelineView:
        with operation():
            return TimelineView.build(service.create(request))

    @app.get("/v1/timelines/{draft_id}")
    def read(draft_id: DraftId, version_sha256: Sha256 | None = None) -> TimelineView:
        with operation():
            return TimelineView.build(service.read(draft_id, version_sha256))

    @app.put("/v1/timelines/{draft_id}")
    def save(draft_id: DraftId, request: TimelineSave) -> TimelineView:
        with operation():
            return TimelineView.build(service.save(draft_id, request))

    @app.get("/v1/timelines/{draft_id}/audio-options")
    def audio_options(draft_id: DraftId, version_sha256: Sha256) -> tuple[TimelineAudioOption, ...]:
        with operation():
            return service.audio_options(service.read(draft_id, version_sha256))

    @app.post("/v1/timelines/{draft_id}/previews", status_code=202)
    def preview(draft_id: DraftId, request: PreviewRequest, response: Response) -> RenderTicket:
        with operation():
            version = service.read(draft_id, request.version_sha256)
            board = storyboard_for(version, service.verify(version))
            prefix = f"assets/.timeline-previews/{version.identity()}"
            output = f"timeline-preview-{version.identity()}-{uuid4().hex}.mp4"
            submission = RenderSubmission(storyboard=f"{prefix}/storyboard.json", output=output)

            def complete(result: RenderResult) -> None:
                expected = project.resolve(f"{settings.output_directory}/{output}")
                if Path(result.output_path) != expected:
                    raise ValueError("The renderer returned a different preview path.")
                folder = project.resolve(prefix)
                archive_shared_json(
                    folder,
                    f"preview-{Path(output).stem}.json",
                    {
                        "sha256": file_sha256(expected),
                        "captions_sha256": file_sha256(project.resolve(f"{prefix}/captions.srt")),
                        "version_sha256": version.identity(),
                    },
                )

            ticket = get_queue().submit(
                submission,
                RenderRequest(storyboard=board, output_path=output, profile=settings.profile),
                prepare=lambda: prepare_preview(service, version, board),
                on_complete=complete,
            )
            response.headers["Location"] = f"/v1/render-jobs/{ticket.job_id}"
            return ticket

    @app.get("/v1/timelines/{draft_id}/previews/{job_id}/{artifact}")
    def playback(
        draft_id: DraftId,
        job_id: JobId,
        artifact: Literal["video", "captions"],
        version_sha256: Sha256,
    ) -> FileResponse:
        with operation():
            version = service.read(draft_id, version_sha256)
            ticket = get_queue().read(job_id)
            if (
                ticket is None
                or ticket.state != "completed"
                or not ticket.request.output.startswith(f"timeline-preview-{version.identity()}-")
                or ticket.request.storyboard
                != f"assets/.timeline-previews/{version.identity()}/storyboard.json"
            ):
                raise FileNotFoundError("Verified preview is unavailable.")
            receipt = _preview_receipt(project, ticket.request)
            target = project.resolve(f"{settings.output_directory}/{ticket.request.output}")
            if (
                not isinstance(receipt, dict)
                or receipt.get("version_sha256") != version.identity()
                or receipt.get("sha256") != file_sha256(target)
            ):
                raise ValueError("Preview receipt or media changed.")
            if artifact == "captions":
                captions = project.resolve(
                    f"assets/.timeline-previews/{version.identity()}/captions.srt"
                )
                if receipt.get("captions_sha256") != file_sha256(captions):
                    raise ValueError("Preview captions changed.")
                return FileResponse(
                    captions,
                    media_type="application/x-subrip",
                    filename="captions.srt",
                )
            return FileResponse(target, media_type="video/mp4")

    def run_generation(version: TimelineVersion, request: Regeneration) -> ImageCandidate:
        from ai_film_studio.image_provider.interfaces.cli import _runtime

        if image_profile is None:
            raise ApiError(
                503, "image_provider_unavailable", "No local image profile is configured."
            )
        source = LocalCreativeInput(project.root)
        profile = ModelProfile.model_validate(project.read_json(image_profile))
        runtime = _runtime(project.root)
        if project.resolve(f".images/jobs/{request.operation_id}").exists():
            previous = store.load_batch(request.operation_id).shots[0].request
            if (
                previous.revision_id,
                previous.content_sha256,
                previous.shot_id,
                previous.seed,
                previous.model_profile_sha256,
            ) != (
                version.source_revision_id,
                version.source_sha256,
                request.shot_id,
                request.seed,
                profile.identity(),
            ):
                raise TimelineConflict("This operation ID belongs to a different request.")
            batch = resume_batch(
                source, request.operation_id, runtime, store, reference_reader=source
            )
        else:
            batch = generate_batch(
                source,
                version.source_revision_id,
                version.source_sha256,
                profile,
                runtime,
                store,
                job_id=request.operation_id,
                shot_id=request.shot_id,
                seed=request.seed,
            )
        return store.read(batch.shots[0].candidate_id)

    @app.post("/v1/timelines/{draft_id}/regenerations")
    def regenerate(draft_id: DraftId, request: Regeneration) -> ImageCandidate:
        with operation():
            version = service.read(draft_id, request.version_sha256)
            if request.shot_id not in version.edit.starts():
                raise ValueError("The selected shot is outside the timeline.")
            with ResourceCoordinator(None).project_lock(project.root):
                folder = project.resolve(".timelines/regenerations")
                _mkdir(folder)
                name = f"{request.operation_id}.json"
                intent = {"draft_id": draft_id, **request.model_dump(mode="json")}
                existing = read_shared_json(folder, name)
                if existing is None:
                    archive_shared_json(folder, name, intent)
                elif existing != intent:
                    raise TimelineConflict("This operation ID belongs to a different request.")
            candidate = (regenerator or run_generation)(version, request)
            if (candidate.revision_id, candidate.content_sha256, candidate.shot_id) != (
                version.source_revision_id,
                version.source_sha256,
                request.shot_id,
            ):
                raise ValueError("The alternate candidate does not match the selected shot.")
            return candidate

    def read_candidate(draft_id: str, candidate_id: str, digest: str) -> ImageCandidate:
        version = service.read(draft_id, digest)
        candidate = store.read(candidate_id)
        if (candidate.revision_id, candidate.content_sha256) != (
            version.source_revision_id,
            version.source_sha256,
        ) or candidate.shot_id not in version.edit.starts():
            raise ValueError("Candidate is outside this timeline.")
        return candidate

    @app.get("/v1/timelines/{draft_id}/candidates/{candidate_id}")
    def candidate_image(
        draft_id: DraftId, candidate_id: SafeIdentifier, version_sha256: Sha256
    ) -> FileResponse:
        with operation():
            candidate = read_candidate(draft_id, candidate_id, version_sha256)
            return FileResponse(project.resolve(candidate.image_path), media_type="image/png")

    @app.post("/v1/timelines/{draft_id}/image-approvals")
    def approve(draft_id: DraftId, request: SelectionApproval) -> ImageApproval:
        with operation():
            candidate = read_candidate(draft_id, request.candidate_id, request.version_sha256)
            return approve_candidate(
                store,
                lambda: ResourceCoordinator(None).project_lock(project.root),
                candidate.candidate_id,
                request.image_sha256,
                confirmed=request.confirm,
            )
