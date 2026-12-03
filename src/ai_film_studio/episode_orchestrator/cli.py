"""Prepare and render an episode from approved local artifacts."""

from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]
Images = Annotated[str, typer.Option("--image-export")]
Speech = Annotated[str, typer.Option("--speech-job")]
Approvals = Annotated[str, typer.Option("--speech-approvals")]


def _prepare(root: Path, images: str, speech: str, approvals: str) -> Path:
    from ai_film_studio.episode_orchestrator.prepare import prepare_episode
    from ai_film_studio.interfaces.cli_errors import safe_error_text
    from ai_film_studio.storyboard.domain.errors import StoryboardError
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    try:
        with ResourceCoordinator(None).project_lock(root.absolute()):
            return prepare_episode(root.absolute(), images, speech, approvals)
    except (OSError, ValueError, StoryboardError) as exc:
        typer.echo(f"ERROR [EPISODE_PREPARATION] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def prepare(
    project_root: Root, image_export: Images, speech_job: Speech, speech_approvals: Approvals
) -> None:
    """Verify and stage approved inputs without rendering."""
    typer.echo(_prepare(project_root, image_export, speech_job, speech_approvals))


@app.command()
def render(
    project_root: Root,
    image_export: Images,
    speech_job: Speech,
    speech_approvals: Approvals,
    output: Annotated[str, typer.Option("--output")],
) -> None:
    """Stage approved assets and invoke the recoverable local renderer."""
    from ai_film_studio.interfaces.cli import render_command

    storyboard = _prepare(project_root, image_export, speech_job, speech_approvals)
    render_command(storyboard, storyboard.parent, output, overwrite=False, no_cache=False)
