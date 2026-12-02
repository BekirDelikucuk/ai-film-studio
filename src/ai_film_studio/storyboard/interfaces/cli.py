"""Public storyboard commands with stable exit codes and lazy local composition."""

import asyncio
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from pydantic import ValidationError

from ai_film_studio.interfaces.cli_errors import safe_error_text
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    GenerationCancelled,
    ModelIdentityMismatch,
    ModelUnavailable,
    PersistenceError,
    ProtectedOutputError,
    ProviderStateUncertain,
    ProviderTimeout,
    ProviderUnavailable,
    ResourceBusyError,
    RevisionCommittedError,
)
from ai_film_studio.storyboard.infrastructure.narrative_editing import (
    NarrativeEditCommitted,
    NarrativeEditor,
)
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

if TYPE_CHECKING:
    from ai_film_studio.storyboard.bootstrap import StoryboardFactory
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

app = typer.Typer(
    help="Generate, validate and review local creative storyboards.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
Root = Annotated[Path, typer.Option("--project-root", help="Existing authorized local project.")]
Expected = Annotated[
    str, typer.Option("--expected-content-sha256", help="Exact reviewed content hash.")
]


def _factory() -> "StoryboardFactory":
    from ai_film_studio.storyboard.bootstrap import build_storyboard_factory

    return build_storyboard_factory()


def _root(path: Path) -> Path:
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    absolute = path if path.is_absolute() or path.drive else Path.cwd() / path
    try:
        return ProjectStorage(absolute).root
    except (OSError, PersistenceError, RuntimeError) as exc:
        raise CreativeValidationError(
            "Project root must be an existing authorized local directory."
        ) from exc


def _input(storage: "ProjectStorage", filename: Path) -> tuple[str, object]:
    try:
        if filename.is_absolute():
            filename = filename.relative_to(storage.root)
        elif filename.drive:
            raise ValueError("Drive-relative paths are unsupported.")
        reference = filename.as_posix()
        return reference, storage.read_json(reference)
    except (FileNotFoundError, PersistenceError, ValueError) as exc:
        raise CreativeValidationError(
            "Input must be a readable JSON file within the project root."
        ) from exc


def classify_storyboard_error(error: BaseException) -> tuple[int, str]:
    """Map storyboard-specific status without altering renderer diagnostics."""
    if isinstance(error, (RevisionCommittedError, NarrativeEditCommitted)):
        return 6, "REVISION_COMMITTED"
    if isinstance(error, (KeyboardInterrupt, asyncio.CancelledError, GenerationCancelled)):
        return 130, "CANCELLED"
    if isinstance(error, (ProtectedOutputError, ModelIdentityMismatch)):
        return 4, "IDENTITY_CONFLICT"
    if isinstance(error, ProviderTimeout) or (
        isinstance(error, ProviderStateUncertain)
        and isinstance(error.__cause__, (TimeoutError, ProviderTimeout))
    ):
        return 5, "DEADLINE_EXCEEDED"
    if isinstance(error, (ModelUnavailable, ProviderUnavailable)):
        return 3, "PROVIDER_UNAVAILABLE"
    if isinstance(error, (CreativeValidationError, ValidationError, FileNotFoundError)):
        return 2, "INVALID_INPUT"
    if isinstance(error, ResourceBusyError):
        return 1, "RESOURCE_BUSY"
    if isinstance(error, ProviderStateUncertain):
        return 1, "RESOURCE_UNCERTAIN"
    return 1, "STORYBOARD_FAILURE"


@contextmanager
def _report_failures() -> Iterator[None]:
    try:
        yield
    except (Exception, KeyboardInterrupt, asyncio.CancelledError) as exc:
        code, label = classify_storyboard_error(exc)
        message = safe_error_text(exc) or "Operation interrupted."
        typer.echo(f"ERROR [{label}] {message}", err=True)
        raise typer.Exit(code) from exc


def _show(payload: object) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=True, sort_keys=True))


@app.command("generate")
def generate(
    brief: Path,
    project_root: Root,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Bypass generation cache reuse.")
    ] = False,
) -> None:
    """Generate a technically verified creative revision from a local brief."""
    from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief

    with _report_failures():
        factory = _factory()
        root = _root(project_root)
        _, payload = _input(factory.storage(root), brief)
        validated = EpisodeBrief.model_validate(payload)
        result = asyncio.run(factory.generation(root).generate(validated, use_cache=not no_cache))
        _show(
            {
                "job": result.job.model_dump(mode="json"),
                "revision": result.revision.model_dump(mode="json"),
            }
        )


@app.command("validate")
def validate(document: Path, project_root: Root) -> None:
    """Validate a versioned creative input or a complete managed revision."""
    from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
    from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
    from ai_film_studio.storyboard.domain.shot_plan import SceneAllocation, ShotPlan
    from ai_film_studio.storyboard.domain.story_outline import StoryOutline

    with _report_failures():
        factory = _factory()
        root = _root(project_root)
        reference, payload = _input(factory.storage(root), document)
        if not isinstance(payload, dict):
            raise CreativeValidationError("Creative documents must contain a JSON object.")
        parts = reference.split("/")
        if "fps" in payload or (len(parts) == 4 and parts[:2] == ["creative", "revisions"]):
            if (
                len(parts) != 4
                or parts[:2] != ["creative", "revisions"]
                or parts[3] not in {"creative-storyboard.json", "revision.json"}
            ):
                raise CreativeValidationError(
                    "Validate the managed revision with its required sources."
                )
            revision = factory.revisions(root).read_revision(parts[2])
            _show({"valid": True, "revision": revision.metadata.model_dump(mode="json")})
            return
        model: EpisodeBrief | StoryOutline | ShotPlan | SceneAllocation | ScreenplayDraft
        if "target_duration_frames" in payload:
            model = EpisodeBrief.model_validate(payload)
        elif "story_beats" in payload:
            model = StoryOutline.model_validate(payload)
        elif "shots" in payload:
            model = ShotPlan.model_validate(payload)
        elif "brief_content_sha256" in payload:
            model = SceneAllocation.model_validate(payload)
        elif "scenes" in payload:
            model = ScreenplayDraft.model_validate(payload)
        else:
            raise CreativeValidationError("Unsupported versioned creative document.")
        _show({"valid": True, "type": type(model).__name__, "episode_id": model.episode_id})


@app.command("inspect")
def inspect(identifier: str, project_root: Root) -> None:
    """Inspect a logical job, execution or verified revision and its approval state."""
    with _report_failures():
        factory = _factory()
        root = _root(project_root)
        jobs = factory.jobs(root)
        if identifier.startswith("job-"):
            history = jobs.read_history(identifier)
            jobs.read_brief(identifier)
            latest = jobs.read_execution(history.latest_execution_id)
            _show(
                {
                    "history": history.model_dump(mode="json"),
                    "execution": latest.model_dump(mode="json"),
                }
            )
        elif identifier.startswith("exec-"):
            _show(jobs.read_execution(identifier).model_dump(mode="json"))
        elif identifier.startswith("rev-"):
            revision = factory.revisions(root).read_revision(identifier)
            approval = factory.approval(root).status(identifier)
            _show(
                {
                    "revision": revision.metadata.model_dump(mode="json"),
                    "sources": revision.sources.model_dump(mode="json"),
                    "approval": approval.model_dump(mode="json") if approval else None,
                }
            )
        else:
            raise CreativeValidationError(
                "Expected an application job, execution or revision identity."
            )


@app.command("edit")
def edit(
    revision_id: str, edited_document: Path, project_root: Root, expected_content_sha256: Expected
) -> None:
    """Publish an unapproved manual revision after checking the source identity."""
    with _report_failures():
        factory = _factory()
        root = _root(project_root)
        _, payload = _input(factory.storage(root), edited_document)
        revision = factory.editor(root).edit(
            revision_id,
            payload,
            expected_content_sha256=expected_content_sha256,
        )
        _show(revision.model_dump(mode="json"))


@app.command("edit-narrative")
def edit_narrative(
    revision_id: str,
    edit_request: Path,
    project_root: Root,
    expected_content_sha256: Expected,
    operation_id: Annotated[str, typer.Option("--operation-id")],
) -> None:
    """Publish or recover an unapproved narrative revision without inference."""
    with _report_failures():
        factory = _factory()
        root = _root(project_root)
        storage = factory.storage(root)
        _, payload = _input(storage, edit_request)
        revision = NarrativeEditor(storage, ResourceCoordinator(None)).edit(
            revision_id,
            payload,
            expected_content_sha256=expected_content_sha256,
            operation_id=operation_id,
        )
        _show(revision.model_dump(mode="json"))


@app.command("approve")
def approve(
    revision_id: str,
    project_root: Root,
    expected_content_sha256: Expected,
    confirm: Annotated[
        bool, typer.Option("--confirm", help="Explicitly approve the reviewed revision.")
    ] = False,
    note: Annotated[str, typer.Option("--note", help="Optional reviewer note.")] = "",
) -> None:
    """Record human approval for the exact verified revision and content hash."""
    with _report_failures():
        result = (
            _factory()
            .approval(_root(project_root))
            .approve(
                revision_id,
                expected_content_sha256=expected_content_sha256,
                confirm=confirm,
                note=note,
            )
        )
        _show(result.model_dump(mode="json"))


@app.command("resume")
def resume(job_id: str, project_root: Root) -> None:
    """Resume a recoverable job from its immutable brief and verified evidence."""
    with _report_failures():
        result = asyncio.run(_factory().generation(_root(project_root)).resume(job_id))
        _show(
            {
                "job": result.job.model_dump(mode="json"),
                "revision": result.revision.model_dump(mode="json"),
            }
        )


@app.command("regenerate-shot")
def regenerate_shot(
    revision_id: str,
    shot_id: str,
    project_root: Root,
    expected_content_sha256: Expected,
    instruction: Annotated[
        str, typer.Option("--instruction", help="Optional creative direction.")
    ] = "",
) -> None:
    """Generate fresh visual content for just one shot and publish a new revision."""
    with _report_failures():
        result = asyncio.run(
            _factory()
            .regeneration(_root(project_root))
            .regenerate(
                revision_id,
                shot_id,
                expected_content_sha256=expected_content_sha256,
                instruction=instruction,
            )
        )
        _show(
            {
                "revision": result.revision.model_dump(mode="json"),
                "identical_content": result.identical_content,
            }
        )


@app.command("recover-resources")
def recover_resources(
    confirm_provider_restarted: Annotated[
        bool,
        typer.Option(
            "--confirm-provider-restarted",
            help="Confirm Ollama restart after the incident and external client quiescence.",
        ),
    ] = False,
) -> None:
    """Verify operator-assisted recovery of the shared Ollama resource state."""
    with _report_failures():
        if not confirm_provider_restarted:
            raise CreativeValidationError(
                "Confirm Ollama restart after the incident and external client quiescence."
            )
        result = asyncio.run(
            _factory().recover(
                operator_confirmed_restart=True,
                operator_confirmed_clients_quiescent=True,
            )
        )
        _show(result)
