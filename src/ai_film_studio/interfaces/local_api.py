"""Loopback REST adapter for the local production engine."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event
from typing import Annotated

from fastapi import FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ai_film_studio.application.local_render_queue import (
    JobId,
    LocalRenderQueue,
    RenderBusyError,
    Renderer,
    RenderSubmission,
    RenderTicket,
)
from ai_film_studio.bootstrap import (
    build_inspection_dependencies,
    build_render_dependencies,
    build_validation_dependencies,
)
from ai_film_studio.config import ApplicationSettings
from ai_film_studio.domain.errors import DependencyError, FilmStudioError, OutputExistsError
from ai_film_studio.domain.media import StreamMetadata
from ai_film_studio.domain.models import Storyboard
from ai_film_studio.domain.progress import RenderProgress
from ai_film_studio.domain.render_job import RenderJob
from ai_film_studio.domain.render_request import RenderRequest, RenderResult
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.infrastructure.manifest import LocalJobManifestRepository
from ai_film_studio.infrastructure.project_layout import LocalProjectLayout
from ai_film_studio.infrastructure.render_ticket_store import LocalRenderTicketStore
from ai_film_studio.infrastructure.storyboard_loader import LocalStoryboardLoader
from ai_film_studio.interfaces.project_inventory import (
    InventoryKind,
    InventoryPage,
    ProjectInventory,
    ProjectSummary,
)
from ai_film_studio.interfaces.timeline_api import Regenerator, can_recover_render, mount_timelines
from ai_film_studio.storyboard.domain.errors import StoryboardError
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.timeline.service import TimelineService


class InputPath(StoryboardDocument):
    path: str = Field(min_length=1, max_length=512)


class StoryboardSummary(StoryboardDocument):
    storyboard_id: str
    shots: int
    frames: int


class MediaSummary(StoryboardDocument):
    path: str
    formats: tuple[str, ...]
    streams: tuple[StreamMetadata, ...]
    duration_seconds: str | None
    file_size_bytes: int | None


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(
    project_root: Path,
    *,
    renderer: Renderer | None = None,
    dashboard_dir: Path | None = None,
    timeline_image_profile: str | None = None,
    timeline_regenerator: Regenerator | None = None,
) -> FastAPI:
    settings = ApplicationSettings(project_root=project_root.absolute())
    project = ProjectStorage(settings.project_root)
    inventory = ProjectInventory(project)
    jobs_path = project.resolve(".api-jobs")
    queue: LocalRenderQueue | None = None

    def active_queue() -> LocalRenderQueue:
        assert queue is not None
        return queue

    def run_render(
        request: RenderRequest, observe: Callable[[RenderProgress], None], stop: Event
    ) -> RenderResult:
        return build_render_dependencies(settings).render_service.render(
            request, observer=observe, cancel_event=stop
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        nonlocal queue
        with ResourceCoordinator(jobs_path).shared_lock():
            queue = LocalRenderQueue(LocalRenderTicketStore(jobs_path), renderer or run_render)
            try:
                layout = LocalProjectLayout().prepare(settings, initialize=True)

                def load_renderer_job(job_id: str) -> RenderJob | None:
                    if not layout.jobs_root.exists():
                        return None
                    return LocalJobManifestRepository(layout.jobs_root).load(job_id)

                queue.recover(load_renderer_job, lambda ticket: can_recover_render(project, ticket))
                yield
            finally:
                queue.close()

    app = FastAPI(
        title="AI Film Studio",
        version="1.0",
        lifespan=lifespan,
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: Exception) -> Response:
        assert isinstance(exc, ApiError)
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def malformed(_request: Request, _exc: Exception) -> Response:
        return _error(422, "invalid_request", "The request does not match the route contract.")

    @app.exception_handler(FilmStudioError)
    @app.exception_handler(StoryboardError)
    async def workflow_error(_request: Request, exc: Exception) -> Response:
        if isinstance(exc, OutputExistsError):
            return _error(409, "output_exists", "The output already exists.")
        if isinstance(exc, DependencyError):
            return _error(503, "tools_unavailable", "Required local media tools are unavailable.")
        return _error(422, "invalid_input", "The requested input could not be validated.")

    def input_file(reference: str) -> Path:
        path = project.resolve(reference)
        if not path.is_file():
            raise ApiError(404, "input_missing", "The project input was not found.")
        return path

    def load_storyboard(reference: str) -> Storyboard:
        return LocalStoryboardLoader().load(input_file(reference))

    @app.post("/v1/storyboards/validate")
    def validate(request: InputPath) -> StoryboardSummary:
        storyboard = load_storyboard(request.path)
        build_validation_dependencies(settings).storyboard_validator.validate(storyboard)
        return StoryboardSummary(
            storyboard_id=storyboard.storyboard_id,
            shots=storyboard.shot_count,
            frames=storyboard.total_frames,
        )

    @app.post("/v1/media/inspect")
    def inspect(request: InputPath) -> MediaSummary:
        path = input_file(request.path)
        metadata = build_inspection_dependencies().probe.inspect(path, count_frames=True)
        return MediaSummary(
            path=path.relative_to(project.root).as_posix(),
            formats=metadata.format_names,
            streams=metadata.streams,
            file_size_bytes=metadata.file_size_bytes,
            duration_seconds=str(metadata.duration_seconds)
            if metadata.duration_seconds is not None
            else None,
        )

    @app.post("/v1/render-jobs", status_code=202)
    def submit(request: RenderSubmission, response: Response) -> RenderTicket:
        assert queue is not None
        storyboard = load_storyboard(request.storyboard)
        validate_deps = build_validation_dependencies(settings)
        target = validate_deps.path_resolver.resolve_output(request.output)
        if target.suffix.lower() != ".mp4":
            raise ApiError(422, "invalid_output", "Render output requires an MP4 filename.")
        if target.exists():
            raise OutputExistsError("Render output exists.")
        validate_deps.storyboard_validator.validate(storyboard)
        if renderer is None:
            build_inspection_dependencies(tools=settings.tools, timeouts=settings.timeouts)
        try:
            ticket = queue.submit(
                request,
                RenderRequest(
                    storyboard=storyboard,
                    output_path=request.output,
                    profile=settings.profile,
                ),
            )
        except RenderBusyError:
            raise ApiError(409, "renderer_busy", "The local renderer is occupied.") from None
        response.headers["Location"] = f"/v1/render-jobs/{ticket.job_id}"
        return ticket

    @app.get("/v1/render-jobs/{job_id}")
    def status(job_id: JobId) -> RenderTicket:
        assert queue is not None
        ticket = queue.read(job_id)
        if ticket is None:
            raise ApiError(404, "job_missing", "The render job was not found.")
        return ticket

    @app.get("/v1/project")
    def project_summary() -> ProjectSummary:
        return inventory.summary()

    @app.get("/v1/inventory/{kind}")
    def inventory_page(
        kind: InventoryKind, offset: Annotated[int, Query(ge=0)] = 0
    ) -> InventoryPage:
        try:
            return inventory.page(kind, offset)
        except (OSError, ValueError, FilmStudioError, StoryboardError, ImageProviderError):
            raise ApiError(
                422, "invalid_inventory", "Managed inventory evidence could not be verified."
            ) from None

    mount_timelines(
        app,
        TimelineService(project),
        settings,
        active_queue,
        timeline_image_profile,
        timeline_regenerator,
    )

    if dashboard_dir is not None:
        distribution = ProjectStorage(dashboard_dir.absolute())
        index = distribution.resolve("index.html")
        if not index.is_file():
            raise ValueError("Dashboard build is missing index.html.")
        app.mount(
            "/assets",
            StaticFiles(directory=distribution.resolve("assets")),
            name="dashboard-assets",
        )

        @app.get("/", include_in_schema=False)
        def dashboard() -> FileResponse:
            return FileResponse(index)

    return app
