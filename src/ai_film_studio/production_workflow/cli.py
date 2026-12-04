"""Manage reusable production templates and local preparation batches."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, TypeVar

import typer
from pydantic import TypeAdapter

from ai_film_studio.domain.errors import FilmStudioError
from ai_film_studio.interfaces.cli_errors import safe_error_text
from ai_film_studio.production_workflow.models import BatchPlan, Template
from ai_film_studio.production_workflow.service import ProductionService
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.validation import Sha256, StoryboardDocument

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]
_Document = TypeVar("_Document", bound=StoryboardDocument)


@contextmanager
def _service(root: Path) -> Iterator[ProductionService]:
    try:
        yield ProductionService(root.absolute())
    except (FilmStudioError, OSError, ValueError) as exc:
        typer.echo(f"ERROR [PRODUCTION_FAILURE] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


def _read(service: ProductionService, reference: str, model: type[_Document]) -> _Document:
    return model.model_validate_json(canonical_json(service.project.read_json(reference)))


def _echo(record: object) -> None:
    typer.echo(canonical_json(record).decode("utf-8"))


def _digest(value: str) -> str:
    return TypeAdapter(Sha256).validate_python(value)


@app.command("publish-template")
def publish_template(template: str, project_root: Root) -> None:
    """Publish a project-relative template and print its digest."""
    with _service(project_root) as service:
        _echo({"template_sha256": service.publish_template(_read(service, template, Template))})


@app.command("create")
def create(plan: str, project_root: Root) -> None:
    """Create a batch checkpoint from a project-relative plan."""
    with _service(project_root) as service:
        _echo(service.create(_read(service, plan, BatchPlan)))


@app.command("bind")
def bind(
    batch: str,
    episode_id: str,
    project_root: Root,
    image_export: Annotated[str, typer.Option("--image-export")],
    speech_job: Annotated[str, typer.Option("--speech-job")],
    speech_approvals: Annotated[str, typer.Option("--speech-approvals")],
) -> None:
    """Pin upstream asset evidence for one episode."""
    with _service(project_root) as service:
        _echo(service.bind(_digest(batch), episode_id, image_export, speech_job, speech_approvals))


@app.command("status")
def status(batch: str, project_root: Root) -> None:
    """Show the template, episode sources and their checkpoint states."""
    with _service(project_root) as service:
        plan, state = service.status(_digest(batch))
        _echo(
            {
                "plan": plan,
                "checkpoint": state,
                "template": service.store.template(plan.template_sha256),
            }
        )


@app.command("resume")
def resume(batch: str, project_root: Root) -> None:
    """Resume local preparation for the batch in its declared episode order."""
    with _service(project_root) as service:
        state = service.resume(_digest(batch))
        _echo(state)
        if any(episode.status == "failed" for episode in state.episodes):
            raise typer.Exit(1)
