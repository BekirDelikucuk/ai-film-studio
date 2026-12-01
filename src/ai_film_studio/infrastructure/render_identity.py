"""Local content identity adapter for render orchestration."""

from threading import Event

from ai_film_studio.application.validator import ValidatedShot
from ai_film_studio.domain.errors import DependencyError
from ai_film_studio.domain.models import OutputProfile, Storyboard
from ai_film_studio.infrastructure.cache_keys import (
    RENDERER_VERSION,
    MediaToolIdentity,
    build_cache_key,
    inspect_tool_identity,
    storyboard_hash,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegExecutables
from ai_film_studio.infrastructure.process_runner import ProcessRunner


class LocalRenderIdentity:
    """Use one inspected tool identity per render attempt."""

    def __init__(
        self,
        tools: FFmpegExecutables,
        runner: ProcessRunner,
        identity: MediaToolIdentity,
    ) -> None:
        self._tools = tools
        self._runner = runner
        self._identity = MediaToolIdentity.model_validate(identity)

    @property
    def renderer_version(self) -> str:
        return RENDERER_VERSION

    @property
    def ffmpeg_version(self) -> str:
        return self._identity.ffmpeg_version

    def storyboard_digest(
        self,
        storyboard: Storyboard,
    ) -> str:
        return storyboard_hash(storyboard)

    def shot_key(
        self,
        shot: ValidatedShot,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> str:
        return build_cache_key(
            shot.shot,
            shot.image_path,
            shot.audio_path,
            profile=profile,
            tools=self._identity,
            renderer_version=self.renderer_version,
            cancel_event=cancel_event,
        )

    def verify_tools(
        self,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        current = inspect_tool_identity(
            self._tools,
            self._runner,
            cancel_event=cancel_event,
        )

        if current != self._identity:
            raise DependencyError("Local media tools changed during the render attempt.")


class LocalRenderIdentityFactory:
    """Inspect local media tools at the beginning of each job."""

    def __init__(
        self,
        tools: FFmpegExecutables,
        runner: ProcessRunner,
    ) -> None:
        self._tools = tools
        self._runner = runner

    def create(
        self,
        *,
        cancel_event: Event | None = None,
    ) -> LocalRenderIdentity:
        identity = inspect_tool_identity(
            self._tools,
            self._runner,
            cancel_event=cancel_event,
        )

        return LocalRenderIdentity(
            self._tools,
            self._runner,
            identity,
        )
