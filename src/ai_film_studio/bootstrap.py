"""Production dependency construction for local film operations."""

from dataclasses import dataclass

from ai_film_studio.application.render_service import RenderService
from ai_film_studio.application.validator import StoryboardValidator
from ai_film_studio.config import (
    ApplicationSettings,
    TimeoutSettings,
    ToolSettings,
)
from ai_film_studio.infrastructure.artifact_cache import LocalArtifactCache
from ai_film_studio.infrastructure.atomic_output_publisher import (
    AtomicOutputPublisher,
)
from ai_film_studio.infrastructure.audio_composer import FFmpegAudioComposer
from ai_film_studio.infrastructure.audio_composition_verifier import (
    FFmpegAudioCompositionVerifier,
)
from ai_film_studio.infrastructure.audio_normalizer import FFmpegAudioNormalizer
from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
from ai_film_studio.infrastructure.complete_shot_renderer import (
    FFmpegCompleteShotRenderer,
)
from ai_film_studio.infrastructure.complete_shot_verifier import (
    FFmpegCompleteShotVerifier,
)
from ai_film_studio.infrastructure.decode_validator import FFmpegDecodeValidator
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
    FFmpegExecutables,
)
from ai_film_studio.infrastructure.ffprobe import FFprobeAdapter
from ai_film_studio.infrastructure.filesystem import LocalPathResolver
from ai_film_studio.infrastructure.final_media_composer import (
    FFmpegFinalMediaComposer,
)
from ai_film_studio.infrastructure.final_media_verifier import (
    FFmpegFinalMediaVerifier,
)
from ai_film_studio.infrastructure.image_validator import PillowImageValidator
from ai_film_studio.infrastructure.job_artifact_registrar import (
    LocalJobArtifactRegistrar,
)
from ai_film_studio.infrastructure.manifest import LocalJobManifestRepository
from ai_film_studio.infrastructure.process_runner import ProcessRunner
from ai_film_studio.infrastructure.project_layout import (
    LocalProjectLayout,
    ProjectLayout,
)
from ai_film_studio.infrastructure.render_identity import (
    LocalRenderIdentityFactory,
)
from ai_film_studio.infrastructure.render_workspace import (
    LocalRenderWorkspaceFactory,
)
from ai_film_studio.infrastructure.shot_renderer import FFmpegShotRenderer
from ai_film_studio.infrastructure.video_composer import FFmpegVideoComposer
from ai_film_studio.infrastructure.video_composition_verifier import (
    FFmpegVideoCompositionVerifier,
)


@dataclass(frozen=True, slots=True)
class ValidationDependencies:
    """Read-only dependencies for storyboard validation."""

    settings: ApplicationSettings
    layout: ProjectLayout
    path_resolver: LocalPathResolver
    image_validator: PillowImageValidator
    audio_validator: WaveAudioValidator
    storyboard_validator: StoryboardValidator


@dataclass(frozen=True, slots=True)
class InspectionDependencies:
    """Project-independent local media inspection dependencies."""

    executables: FFmpegExecutables
    runner: ProcessRunner
    probe: FFprobeAdapter
    decoder: FFmpegDecodeValidator


@dataclass(frozen=True, slots=True)
class RenderDependencies:
    """Complete production dependency graph for local rendering."""

    validation: ValidationDependencies
    inspection: InspectionDependencies
    manifest_repository: LocalJobManifestRepository
    artifact_cache: LocalArtifactCache
    render_service: RenderService


def _build_validation(
    settings: ApplicationSettings,
    layout: ProjectLayout,
) -> ValidationDependencies:
    paths = LocalPathResolver(
        layout.project_root,
        layout.asset_root,
        layout.output_root,
    )

    images = PillowImageValidator()
    audio = WaveAudioValidator()

    validator = StoryboardValidator(
        paths,
        images,
        audio,
    )

    return ValidationDependencies(
        settings=settings,
        layout=layout,
        path_resolver=paths,
        image_validator=images,
        audio_validator=audio,
        storyboard_validator=validator,
    )


def build_validation_dependencies(
    settings: ApplicationSettings,
) -> ValidationDependencies:
    """Construct validation without tools or filesystem writes."""

    settings = ApplicationSettings.model_validate(settings)

    layout = LocalProjectLayout().prepare(
        settings,
        initialize=False,
    )

    return _build_validation(
        settings,
        layout,
    )


def build_inspection_dependencies(
    *,
    tools: ToolSettings | None = None,
    timeouts: TimeoutSettings | None = None,
) -> InspectionDependencies:
    """Construct local media inspection without project state."""

    tool_settings = ToolSettings() if tools is None else ToolSettings.model_validate(tools)

    timeout_settings = (
        TimeoutSettings() if timeouts is None else TimeoutSettings.model_validate(timeouts)
    )

    executables = FFmpegDiscovery().discover(
        ffmpeg_path=tool_settings.ffmpeg_path,
        ffprobe_path=tool_settings.ffprobe_path,
    )

    runner = ProcessRunner()

    probe = FFprobeAdapter(
        executables.ffprobe,
        runner,
        timeout=timeout_settings.probe_seconds,
    )

    decoder = FFmpegDecodeValidator(
        executables.ffmpeg,
        runner,
        timeout=timeout_settings.decode_seconds,
    )

    return InspectionDependencies(
        executables=executables,
        runner=runner,
        probe=probe,
        decoder=decoder,
    )


def build_render_dependencies(
    settings: ApplicationSettings,
) -> RenderDependencies:
    """Construct the sequential production rendering pipeline."""

    settings = ApplicationSettings.model_validate(settings)

    # Discover tools before creating persistent project directories.
    inspection = build_inspection_dependencies(
        tools=settings.tools,
        timeouts=settings.timeouts,
    )

    layout = LocalProjectLayout().prepare(
        settings,
        initialize=True,
    )

    validation = _build_validation(
        settings,
        layout,
    )

    executables = inspection.executables
    runner = inspection.runner
    probe = inspection.probe
    decoder = inspection.decoder

    limits = settings.timeouts

    shot_verifier = FFmpegCompleteShotVerifier(
        executables.ffmpeg,
        executables.ffprobe,
        runner,
        probe,
        decoder,
        probe_timeout=limits.probe_seconds,
        process_timeout=limits.render_seconds,
    )

    shot_video = FFmpegShotRenderer(
        executables.ffmpeg,
        runner,
        probe,
        decoder,
        timeout=limits.render_seconds,
    )

    shot_audio = FFmpegAudioNormalizer(
        executables.ffmpeg,
        runner,
        probe,
        decoder,
        validation.audio_validator,
        timeout=limits.render_seconds,
    )

    renderer = FFmpegCompleteShotRenderer(
        executables.ffmpeg,
        runner,
        shot_video,
        shot_audio,
        shot_verifier,
        timeout=limits.render_seconds,
    )

    video_verifier = FFmpegVideoCompositionVerifier(
        executables.ffmpeg,
        executables.ffprobe,
        runner,
        probe,
        decoder,
        probe_timeout=limits.probe_seconds,
        process_timeout=limits.composition_seconds,
    )

    audio_verifier = FFmpegAudioCompositionVerifier(
        executables.ffmpeg,
        executables.ffprobe,
        runner,
        probe,
        probe_timeout=limits.probe_seconds,
        process_timeout=limits.composition_seconds,
    )

    video = FFmpegVideoComposer(
        executables.ffmpeg,
        runner,
        video_verifier,
        timeout=limits.composition_seconds,
    )

    audio = FFmpegAudioComposer(
        executables.ffmpeg,
        runner,
        probe,
        audio_verifier,
        timeout=limits.composition_seconds,
    )

    final_verifier = FFmpegFinalMediaVerifier(
        executables.ffprobe,
        runner,
        probe,
        decoder,
        video_verifier,
        audio_verifier,
        probe_timeout=limits.probe_seconds,
    )

    publisher = AtomicOutputPublisher()

    final = FFmpegFinalMediaComposer(
        executables.ffmpeg,
        runner,
        final_verifier,
        publisher,
        timeout=limits.composition_seconds,
    )

    cache = LocalArtifactCache(
        layout.cache_root,
        shot_verifier,
    )

    repository = LocalJobManifestRepository(layout.jobs_root)

    service = RenderService(
        path_resolver=validation.path_resolver,
        output_publisher=publisher,
        storyboard_validator=validation.storyboard_validator,
        image_validator=validation.image_validator,
        audio_validator=validation.audio_validator,
        identity_factory=LocalRenderIdentityFactory(
            executables,
            runner,
        ),
        workspace_factory=LocalRenderWorkspaceFactory(layout.jobs_root),
        manifest_repository=repository,
        artifact_cache=cache,
        artifact_registrar=LocalJobArtifactRegistrar(shot_verifier),
        shot_renderer=renderer,
        video_composer=video,
        audio_composer=audio,
        final_composer=final,
    )

    return RenderDependencies(
        validation=validation,
        inspection=inspection,
        manifest_repository=repository,
        artifact_cache=cache,
        render_service=service,
    )
