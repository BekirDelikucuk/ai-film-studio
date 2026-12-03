"""Validate, assemble and inspect local audio and subtitle plans."""

import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]


@contextmanager
def _project(project_root: Path) -> Iterator[Path]:
    from ai_film_studio.domain.errors import FilmStudioError
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.interfaces.cli_errors import safe_error_text
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    root = project_root.absolute()
    try:
        with ResourceCoordinator(None).project_lock(root):
            yield root
    except (OSError, ValueError, FilmStudioError, ImageProviderError) as exc:
        typer.echo(f"ERROR [AUDIO_SUBTITLES] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def approve(
    document: str,
    project_root: Root,
    confirm: Annotated[bool, typer.Option("--confirm")] = False,
) -> None:
    """Record explicit approval of the selected local audio asset."""
    from ai_film_studio.audio_subtitles.models import AssetApproval
    from ai_film_studio.audio_subtitles.service import publish_approval
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    with _project(project_root) as root:
        if not confirm:
            raise ValueError("Explicit audio approval requires --confirm.")
        approval = AssetApproval.model_validate(ProjectStorage(root).read_json(document))
        publish_approval(root, approval)
        typer.echo(approval.approval_id)


@app.command("validate")
def validate_command(plan: str, project_root: Root) -> None:
    """Validate the planned timeline and approved inputs without mixing."""
    from ai_film_studio.audio_subtitles.service import load_plan, validate
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    with _project(project_root) as root:
        validate(root, load_plan(ProjectStorage(root), plan))
        typer.echo("Audio and subtitle plan verified.")


@app.command("assemble")
def assemble_command(plan: str, project_root: Root) -> None:
    """Create and publish the PCM master and English subtitles."""
    from ai_film_studio.audio_subtitles.service import assemble, load_plan
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    with _project(project_root) as root:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise ValueError("Local FFmpeg executable is required.")
        typer.echo(assemble(root, load_plan(ProjectStorage(root), plan), Path(ffmpeg)))


@app.command("inspect")
def inspect_command(digest: str, project_root: Root) -> None:
    """Verify a published master and subtitle pair."""
    from ai_film_studio.audio_subtitles.service import inspect
    from ai_film_studio.storyboard.application.content_identity import canonical_json

    with _project(project_root) as root:
        typer.echo(canonical_json(inspect(root, digest)).decode("utf-8"))
