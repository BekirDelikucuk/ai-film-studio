"""Durable submission and status tracking for one local renderer worker."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from typing import Annotated, Literal, Protocol
from uuid import uuid4

from pydantic import Field, StringConstraints

from ai_film_studio.domain.enums import RenderStatus
from ai_film_studio.domain.errors import DependencyError, FilmStudioError, OutputExistsError
from ai_film_studio.domain.progress import RenderProgress
from ai_film_studio.domain.render_job import RenderJob
from ai_film_studio.domain.render_request import RenderRequest, RenderResult
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.validation import Sha256, StoryboardDocument

JobId = Annotated[str, StringConstraints(pattern=r"^render-[0-9a-f]{32}$")]
Status = Literal["accepted", "running", "completed", "failed", "interrupted"]
Renderer = Callable[[RenderRequest, Callable[[RenderProgress], None], Event], RenderResult]
_LOG = logging.getLogger(__name__)


class RenderSubmission(StoryboardDocument):
    storyboard: str = Field(min_length=1, max_length=512)
    output: str = Field(min_length=1, max_length=512)


class RenderTicket(StoryboardDocument):
    job_id: JobId
    state: Status
    request: RenderSubmission
    storyboard_sha256: Sha256
    renderer_job_id: str | None = None
    completed_frames: int = Field(default=0, ge=0)
    total_frames: int = Field(gt=0)
    error_code: str | None = None


class RenderBusyError(Exception):
    """The local worker already owns an accepted render."""


class RenderTicketStore(Protocol):
    def read(self, job_id: str) -> RenderTicket | None: ...

    def save(self, ticket: RenderTicket) -> None: ...

    def job_ids(self) -> list[str]: ...


class LocalRenderQueue:
    """Run a single accepted job and report its durable status."""

    def __init__(self, store: RenderTicketStore, renderer: Renderer) -> None:
        self._store = store
        self._renderer = renderer
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio-render")
        self._lock = Lock()
        self._stop = Event()
        self._active: str | None = None

    def close(self) -> None:
        self._stop.set()
        self._worker.shutdown(wait=True)

    def read(self, job_id: str) -> RenderTicket | None:
        with self._lock:
            return self._store.read(job_id)

    def _save(self, ticket: RenderTicket) -> None:
        self._store.save(ticket)

    def recover(
        self,
        load_render_job: Callable[[str], RenderJob | None],
        can_complete: Callable[[RenderTicket], bool] | None = None,
    ) -> None:
        for job_id in self._store.job_ids():
            ticket = self.read(job_id)
            if ticket is None or ticket.state in {"completed", "failed", "interrupted"}:
                continue
            job = load_render_job(ticket.renderer_job_id) if ticket.renderer_job_id else None
            if (
                job is not None
                and job.status is RenderStatus.COMPLETED
                and (can_complete is None or can_complete(ticket))
            ):
                self._save(
                    ticket.model_copy(
                        update={"state": "completed", "completed_frames": ticket.total_frames}
                    )
                )
            elif job is not None and job.status is RenderStatus.FAILED:
                self._save(
                    ticket.model_copy(update={"state": "failed", "error_code": "render_failed"})
                )
            else:
                self._save(
                    ticket.model_copy(
                        update={"state": "interrupted", "error_code": "render_interrupted"}
                    )
                )

    def submit(
        self,
        submission: RenderSubmission,
        request: RenderRequest,
        *,
        prepare: Callable[[], None] | None = None,
        on_complete: Callable[[RenderResult], None] | None = None,
    ) -> RenderTicket:
        with self._lock:
            if self._active is not None or self._stop.is_set():
                raise RenderBusyError()
            ticket = RenderTicket(
                job_id=f"render-{uuid4().hex}",
                state="accepted",
                request=submission,
                storyboard_sha256=content_sha256(request.storyboard),
                total_frames=request.total_frames,
            )
            self._save(ticket)
            self._active = ticket.job_id
            try:
                self._worker.submit(self._run, ticket, request, prepare, on_complete)
            except RuntimeError:
                self._active = None
                self._save(
                    ticket.model_copy(
                        update={"state": "interrupted", "error_code": "worker_unavailable"}
                    )
                )
                raise RenderBusyError() from None
            return ticket

    def _run(
        self,
        ticket: RenderTicket,
        request: RenderRequest,
        prepare: Callable[[], None] | None,
        on_complete: Callable[[RenderResult], None] | None,
    ) -> None:
        current = ticket.model_copy(update={"state": "running"})

        def observe(event: RenderProgress) -> None:
            nonlocal current
            with self._lock:
                current = current.model_copy(
                    update={
                        "renderer_job_id": event.job_id,
                        "completed_frames": event.completed_frames,
                    }
                )
                self._save(current)

        try:
            with self._lock:
                self._save(current)
            if prepare is not None:
                prepare()
            result = self._renderer(request, observe, self._stop)
            if on_complete is not None:
                on_complete(result)
            current = current.model_copy(
                update={
                    "state": "completed",
                    "renderer_job_id": result.job.job_id,
                    "completed_frames": result.total_frames,
                }
            )
        except Exception as error:
            if self._stop.is_set():
                state, code = "interrupted", "render_interrupted"
            elif isinstance(error, OutputExistsError):
                state, code = "failed", "output_exists"
            elif isinstance(error, DependencyError):
                state, code = "failed", "tools_unavailable"
            else:
                state, code = "failed", "render_failed"
                if not isinstance(error, FilmStudioError):
                    _LOG.exception("Unexpected failure in %s", ticket.job_id)
            current = current.model_copy(update={"state": state, "error_code": code})
        finally:
            with self._lock:
                try:
                    self._save(current)
                finally:
                    self._active = None
