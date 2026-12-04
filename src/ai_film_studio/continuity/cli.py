"""Edit and review series continuity with the local CLI."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from pydantic import TypeAdapter

from ai_film_studio.continuity.models import ChangeSet
from ai_film_studio.continuity.service import ContinuityService
from ai_film_studio.continuity.storage import ContinuityConflict
from ai_film_studio.interfaces.cli_errors import safe_error_text
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.errors import ResourceBusyError, StoryboardError
from ai_film_studio.storyboard.domain.validation import SafeIdentifier, Sha256

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]


@contextmanager
def _operation(root: Path) -> Iterator[ContinuityService]:
    try:
        yield ContinuityService(root.absolute())
    except (ContinuityConflict, ResourceBusyError) as exc:
        typer.echo(f"ERROR [CONTINUITY_CONFLICT] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, ValueError, StoryboardError, sqlite3.Error) as exc:
        typer.echo(f"ERROR [CONTINUITY_FAILURE] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


@app.command("list")
def list_series(project_root: Root) -> None:
    """List series and their current revision digests."""
    with _operation(project_root) as service:
        typer.echo(canonical_json(service.list()).decode("utf-8"))


@app.command()
def review(
    series_id: str,
    project_root: Root,
    revision: Annotated[str | None, typer.Option("--revision")] = None,
) -> None:
    """Review current continuity or a specific historical revision."""
    with _operation(project_root) as service:
        series_id = TypeAdapter(SafeIdentifier).validate_python(series_id)
        digest = TypeAdapter(Sha256).validate_python(revision) if revision is not None else None
        typer.echo(canonical_json(service.review(series_id, digest)).decode("utf-8"))


@app.command()
def apply(changes: str, project_root: Root) -> None:
    """Apply a project-relative JSON change set to a series."""
    with _operation(project_root) as service:
        request = ChangeSet.model_validate_json(canonical_json(service.project.read_json(changes)))
        saved = service.apply(request)
        typer.echo(canonical_json({"revision_sha256": saved.identity()}).decode("utf-8"))
