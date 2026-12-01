"""Dependency contracts for local render orchestration."""

from pathlib import Path
from threading import Event
from typing import Protocol

from ai_film_studio.application.validator import ValidatedShot
from ai_film_studio.domain.models import OutputProfile, Storyboard
from ai_film_studio.domain.render_job import RenderArtifact


class RenderIdentity(Protocol):
    """Content and tool identities for one render attempt."""

    @property
    def renderer_version(self) -> str: ...

    @property
    def ffmpeg_version(self) -> str: ...

    def storyboard_digest(
        self,
        storyboard: Storyboard,
    ) -> str: ...

    def shot_key(
        self,
        shot: ValidatedShot,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> str: ...

    def verify_tools(
        self,
        *,
        cancel_event: Event | None = None,
    ) -> None: ...


class RenderIdentityFactory(Protocol):
    """Inspect current tool identities for a new attempt."""

    def create(
        self,
        *,
        cancel_event: Event | None = None,
    ) -> RenderIdentity: ...


class OutputPublisher(Protocol):
    """Preflight an authorized final media destination."""

    def prepare(
        self,
        output_path: Path,
        *,
        overwrite: bool = False,
        cancel_event: Event | None = None,
    ) -> Path: ...


class RenderWorkspace(Protocol):
    """Own private render inputs and intermediate media."""

    @property
    def video_path(self) -> Path: ...

    @property
    def audio_path(self) -> Path: ...

    def snapshot(
        self,
        shot: ValidatedShot,
        *,
        index: int,
        cancel_event: Event | None = None,
    ) -> ValidatedShot: ...

    def artifact_path(
        self,
        index: int,
    ) -> Path: ...

    def cleanup(self) -> None: ...


class RenderWorkspaceFactory(Protocol):
    """Create an isolated workspace for a new persistent job."""

    def create(
        self,
        job_id: str,
    ) -> RenderWorkspace: ...


class JobArtifactRegistrar(Protocol):
    """Register verified job-owned media without shared cache access."""

    def register(
        self,
        path: Path,
        *,
        shot_id: str,
        cache_key: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        cancel_event: Event | None = None,
    ) -> RenderArtifact: ...
