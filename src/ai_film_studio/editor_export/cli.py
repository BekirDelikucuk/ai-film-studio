"""Export a portable local CapCut import package."""

from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True)


@app.command("export")
def export_command(
    request: str,
    project_root: Annotated[Path, typer.Option("--project-root")],
    name: Annotated[str, typer.Option("--name")],
) -> None:
    """Verify and copy approved episode assets into a new portable package."""
    from ai_film_studio.editor_export.service import ExportRequest, export_episode
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.interfaces.cli_errors import safe_error_text
    from ai_film_studio.storyboard.domain.errors import StoryboardError
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    root = project_root.absolute()
    try:
        with ResourceCoordinator(None).project_lock(root):
            plan = ExportRequest.model_validate(ProjectStorage(root).read_json(request))
            output = export_episode(root, name, plan)
    except (OSError, ValueError, StoryboardError, ImageProviderError) as exc:
        typer.echo(f"ERROR [EDITOR_EXPORT] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(output)
