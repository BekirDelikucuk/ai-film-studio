"""Local command-line interface for the AI Film Studio."""

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from ai_film_studio.audio_subtitles.cli import app as audio_subtitles_app
from ai_film_studio.bootstrap import (
    build_inspection_dependencies,
    build_render_dependencies,
    build_validation_dependencies,
)
from ai_film_studio.config import ApplicationSettings
from ai_film_studio.continuity.cli import app as continuity_app
from ai_film_studio.domain.media import MediaMetadata
from ai_film_studio.domain.models import Storyboard
from ai_film_studio.domain.progress import (
    ProgressKind,
    RenderProgress,
)
from ai_film_studio.domain.render_request import (
    RenderRequest,
    RenderResult,
)
from ai_film_studio.editor_export.cli import app as editor_export_app
from ai_film_studio.episode_orchestrator.cli import app as episode_app
from ai_film_studio.image_provider.interfaces.cli import app as image_app
from ai_film_studio.infrastructure.storyboard_loader import (
    LocalStoryboardLoader,
)
from ai_film_studio.long_episode.cli import app as long_episode_app
from ai_film_studio.production_workflow.cli import app as production_workflow_app
from ai_film_studio.registry.cli import app as registry_app
from ai_film_studio.resource_benchmark.cli import app as benchmark_app
from ai_film_studio.speech_provider.cli import app as speech_app
from ai_film_studio.storyboard.interfaces.cli import app as storyboard_app

app = typer.Typer(
    name="ai-film-studio",
    help="Local cinematic film rendering and media inspection.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)


app.add_typer(storyboard_app, name="storyboard")
app.add_typer(image_app, name="image")
app.add_typer(speech_app, name="speech")
app.add_typer(episode_app, name="episode")
app.add_typer(registry_app, name="registry")
app.add_typer(continuity_app, name="continuity")
app.add_typer(benchmark_app, name="benchmark")
app.add_typer(production_workflow_app, name="production")
app.add_typer(audio_subtitles_app, name="audio-subtitles")
app.add_typer(editor_export_app, name="editor")
app.add_typer(long_episode_app, name="long-episode")


StoryboardArgument = Annotated[
    Path,
    typer.Argument(
        help="Local storyboard JSON file.",
    ),
]

ProjectRootOption = Annotated[
    Path,
    typer.Option(
        "--project-root",
        help="Authorized local project directory.",
    ),
]


def _absolute_path(path: Path) -> Path:
    # Preserve traversal and link information for validation.
    return path if path.is_absolute() or path.drive else Path.cwd() / path


def _settings(
    project_root: Path,
) -> ApplicationSettings:
    return ApplicationSettings(project_root=_absolute_path(project_root))


def _safe_terminal_text(value: object) -> str:
    """Render external text without terminal control sequences."""

    text = str(value)

    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in text)


def _print_storyboard(
    console: Console,
    storyboard: Storyboard,
) -> None:
    table = Table(
        title="Storyboard",
        show_header=False,
    )

    table.add_column("Property")
    table.add_column("Value")

    for name, value in (
        ("ID", storyboard.storyboard_id),
        ("Title", storyboard.title),
        ("Shots", str(storyboard.shot_count)),
        ("Frames", str(storyboard.total_frames)),
        (
            "Duration",
            f"{storyboard.total_duration_seconds:.3f} seconds",
        ),
    ):
        table.add_row(
            name,
            Text(_safe_terminal_text(value)),
        )

    console.print(table)


def _print_progress(
    console: Console,
    progress: RenderProgress,
) -> None:
    if progress.kind == ProgressKind.STATE_CHANGED:
        console.print(
            Text(
                f"[{progress.status.value.upper()}] "
                f"{progress.completed_shots}/"
                f"{progress.total_shots} shots"
            )
        )

    elif progress.kind in (
        ProgressKind.SHOT_RENDERED,
        ProgressKind.SHOT_REUSED,
    ):
        label = "CACHE HIT" if progress.kind == ProgressKind.SHOT_REUSED else "RENDERED"

        console.print(
            Text(
                f"{label} | "
                f"{_safe_terminal_text(progress.shot_id)} | "
                f"{progress.completed_frames}/"
                f"{progress.total_frames} frames | "
                f"{progress.frame_completion_percent:.1f}%"
            )
        )

    elif progress.kind == ProgressKind.OUTPUT_PUBLISHED:
        console.print(
            "Verified output published.",
            style="green",
            markup=False,
        )

    elif progress.kind == ProgressKind.WARNING:
        console.print(
            Text(
                f"WARNING: {_safe_terminal_text(progress.message or 'Render warning')}",
                style="yellow",
            )
        )


def _print_result(
    console: Console,
    result: RenderResult,
) -> None:
    table = Table(
        title="Render Result",
        show_header=False,
    )

    table.add_column("Property")
    table.add_column("Value")

    for name, value in (
        ("Job ID", result.job.job_id),
        ("Output", result.output_path),
        ("Shots", str(result.total_shots)),
        ("Frames", str(result.total_frames)),
        (
            "Duration",
            f"{result.media_duration_seconds:.3f} seconds",
        ),
        (
            "Cache hits",
            f"{result.cache_hits}/{result.total_shots}",
        ),
        (
            "Rendered shots",
            str(result.rendered_shots),
        ),
        (
            "Elapsed",
            f"{result.elapsed_seconds:.3f} seconds",
        ),
    ):
        table.add_row(
            name,
            Text(_safe_terminal_text(value)),
        )

    console.print(table)

    console.print(
        "RENDER COMPLETED",
        style="bold green",
        markup=False,
    )


def _display(value: object) -> str:
    return "Unknown" if value is None else str(value)


def _print_metadata(
    console: Console,
    metadata: MediaMetadata,
) -> None:
    summary = Table(
        title="Media Information",
        show_header=False,
    )

    summary.add_column("Property")
    summary.add_column("Value")

    for name, value in (
        ("File", metadata.path),
        (
            "Container",
            ", ".join(metadata.format_names),
        ),
        (
            "Duration (seconds)",
            metadata.duration_seconds,
        ),
        (
            "Size (bytes)",
            metadata.file_size_bytes,
        ),
        ("Streams", metadata.stream_count),
        ("Bit rate", metadata.bit_rate),
    ):
        summary.add_row(
            name,
            Text(_safe_terminal_text(_display(value))),
        )

    console.print(summary)

    for stream in metadata.streams:
        table = Table(
            title=f"Stream {stream.index}",
            show_header=False,
        )

        table.add_column("Property")
        table.add_column("Value")

        properties: list[tuple[str, object]] = [
            ("Type", stream.codec_type),
            ("Codec", stream.codec_name),
            (
                "Duration (seconds)",
                stream.duration_seconds,
            ),
        ]

        if stream.codec_type == "video":
            properties.extend(
                [
                    ("Width", stream.width),
                    ("Height", stream.height),
                    (
                        "Pixel format",
                        stream.pixel_format,
                    ),
                    (
                        "Average FPS",
                        stream.average_frame_rate,
                    ),
                    (
                        "Counted frames",
                        stream.counted_frame_count,
                    ),
                ]
            )

        elif stream.codec_type == "audio":
            properties.extend(
                [
                    (
                        "Sample rate (Hz)",
                        stream.sample_rate,
                    ),
                    ("Channels", stream.channels),
                    (
                        "Channel layout",
                        stream.channel_layout,
                    ),
                    (
                        "Sample format",
                        stream.sample_format,
                    ),
                ]
            )

        for name, stream_value in properties:
            table.add_row(
                name,
                Text(_safe_terminal_text(_display(stream_value))),
            )

        console.print(table)


@app.command("validate")
def validate_command(
    storyboard: StoryboardArgument,
    project_root: ProjectRootOption,
) -> None:
    """Validate a storyboard and all referenced local assets."""

    console = Console()

    document = LocalStoryboardLoader().load(storyboard)

    dependencies = build_validation_dependencies(_settings(project_root))

    dependencies.storyboard_validator.validate(document)

    _print_storyboard(
        console,
        document,
    )

    console.print(
        "VALIDATION PASSED",
        style="bold green",
        markup=False,
    )


@app.command("render")
def render_command(
    storyboard: StoryboardArgument,
    project_root: ProjectRootOption,
    output: Annotated[
        str,
        typer.Option(
            "--output",
            help="Relative MP4 path inside the output directory.",
        ),
    ],
    overwrite: Annotated[
        bool,
        typer.Option(
            "--overwrite",
            help="Authorize replacement of an existing final video.",
        ),
    ] = False,
    no_cache: Annotated[
        bool,
        typer.Option(
            "--no-cache",
            help="Render without shared artifact cache access.",
        ),
    ] = False,
) -> None:
    """Render a verified local MP4 film."""

    console = Console()

    document = LocalStoryboardLoader().load(storyboard)

    settings = _settings(project_root)

    request = RenderRequest(
        storyboard=document,
        output_path=output,
        profile=settings.profile,
        overwrite=overwrite,
        use_cache=not no_cache,
    )

    dependencies = build_render_dependencies(settings)

    _print_storyboard(
        console,
        document,
    )

    def observe(
        progress: RenderProgress,
    ) -> None:
        _print_progress(
            console,
            progress,
        )

    result = dependencies.render_service.render(
        request,
        observer=observe,
    )

    _print_result(
        console,
        result,
    )


@app.command("inspect")
def inspect_command(
    video: Annotated[
        Path,
        typer.Argument(
            help="Local media file to inspect.",
        ),
    ],
) -> None:
    """Display technical metadata for local media."""

    console = Console()

    dependencies = build_inspection_dependencies()

    metadata = dependencies.probe.inspect(
        _absolute_path(video),
        count_frames=True,
    )

    _print_metadata(
        console,
        metadata,
    )
