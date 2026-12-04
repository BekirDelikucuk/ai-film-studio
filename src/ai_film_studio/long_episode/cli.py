"""Stage and assemble approved segments using local media tools."""

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

from ai_film_studio.long_episode.models import EpisodePlan, Segment
from ai_film_studio.storyboard.domain.validation import StoryboardDocument

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]


class AssemblyInput(StoryboardDocument):
    plan: EpisodePlan
    segments: tuple[Segment, ...]


@contextmanager
def _project(path: Path) -> Iterator[Path]:
    from ai_film_studio.domain.errors import FilmStudioError
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.interfaces.cli_errors import safe_error_text
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    try:
        root = path.absolute()
        with ResourceCoordinator(None).project_lock(root):
            yield root
    except (OSError, ValueError, FilmStudioError, ImageProviderError) as exc:
        typer.echo(f"ERROR [LONG_EPISODE] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


def _tool(name: str) -> Path:
    located = shutil.which(name)
    if located is None:
        raise ValueError(f"Required local executable is missing: {name}.")
    return Path(located)


@app.command("stage")
def stage(plan: str, receipt: str, project_root: Root) -> None:
    """Verify and checkpoint one authorized segment."""
    from ai_film_studio.long_episode.service import stage_segment
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    with _project(project_root) as root:
        store = ProjectStorage(root)
        store.read_json(plan)
        scaffold = EpisodePlan.model_validate_json(store.read_bytes(plan))
        segment = Segment.model_validate(store.read_json(receipt))
        typer.echo(stage_segment(root, scaffold, segment, _tool("ffprobe")))


@app.command("assemble")
def assemble(document: str, project_root: Root) -> None:
    """Verify, join and publish the approved long episode."""
    from ai_film_studio.long_episode.service import assemble_episode
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    with _project(project_root) as root:
        store = ProjectStorage(root)
        store.read_json(document)
        inputs = AssemblyInput.model_validate_json(store.read_bytes(document))
        typer.echo(
            assemble_episode(root, inputs.plan, inputs.segments, _tool("ffmpeg"), _tool("ffprobe"))
        )
