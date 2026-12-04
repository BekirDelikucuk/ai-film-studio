"""Local image generation and review commands."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated
from uuid import uuid4

import typer
from pydantic import TypeAdapter

if TYPE_CHECKING:
    from ai_film_studio.image_provider.config import ImageSettings
    from ai_film_studio.image_provider.infrastructure.runtime import ManagedRuntime

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]
ContentHash = Annotated[str, typer.Option("--expected-content-sha256")]
Profile = Annotated[str, typer.Option("--profile")]
References = Annotated[str | None, typer.Option("--references")]


@contextmanager
def _command() -> Iterator[None]:
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.interfaces.cli_errors import ExitCode, safe_error_text
    from ai_film_studio.storyboard.domain.errors import StoryboardError
    from ai_film_studio.storyboard.interfaces.cli import classify_storyboard_error

    try:
        yield
    except (ImageProviderError, StoryboardError, OSError, ValueError, KeyboardInterrupt) as exc:
        code: int
        if isinstance(exc, ImageProviderError):
            code, label = ExitCode.FAILURE, "IMAGE_FAILURE"
        elif isinstance(exc, ValueError):
            code, label = ExitCode.INVALID_INPUT, "INVALID_INPUT"
        else:
            code, label = classify_storyboard_error(exc)
        typer.echo(f"ERROR [{label}] {safe_error_text(exc) or 'Operation interrupted.'}", err=True)
        raise typer.Exit(int(code)) from exc


def _json(store_root: Path, path: str) -> object:
    from ai_film_studio.image_provider.domain.models import RelativePath
    from ai_film_studio.image_provider.infrastructure.storage import (
        MAX_JSON_BYTES,
        CandidateStore,
        strict_json,
    )

    store = CandidateStore(store_root)
    checked = TypeAdapter(RelativePath).validate_python(path)
    target = store.root / checked
    return strict_json(store._read(target.parent, target.name, MAX_JSON_BYTES))


def _runtime(
    root: Path, *, configure: "Callable[[ImageSettings], ImageSettings] | None" = None
) -> "ManagedRuntime":
    import os

    from ai_film_studio.image_provider.bootstrap import build_runtime
    from ai_film_studio.image_provider.config import ImageSettings
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.image_provider.infrastructure.runtime_identity import RuntimePaths

    names = ("PYTHON", "COMFY", "ADAPTER_SOURCE", "MODELS")
    paths = []
    for name in names:
        key = f"AI_FILM_IMAGE_{name}"
        path = Path(os.environ.get(key, ""))
        if not path.is_absolute() or path.drive.startswith("\\") or ".." in path.parts:
            raise ImageProviderError(f"Set {key} to an absolute local path.")
        paths.append(path)
    overrides = {}
    for field, key in (
        ("port", "AI_FILM_IMAGE_PORT"),
        ("min_ram_mib", "AI_FILM_IMAGE_MIN_RAM_MIB"),
        ("min_commit_bytes", "AI_FILM_IMAGE_MIN_COMMIT_BYTES"),
    ):
        if key in os.environ:
            overrides[field] = int(os.environ[key])
    settings = ImageSettings.model_validate(overrides)
    return build_runtime(root, RuntimePaths(*paths), configure(settings) if configure else settings)


def _generate(
    revision: str,
    root: Path,
    content_hash: str,
    profile_path: str,
    shot: str | None,
    references: str | None,
    operation_id: str,
) -> None:
    from ai_film_studio.image_provider.application.service import generate_batch
    from ai_film_studio.image_provider.domain.models import ReferenceBinding
    from ai_film_studio.image_provider.domain.profile import ModelProfile
    from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
    from ai_film_studio.image_provider.infrastructure.storage import CandidateStore

    profile = ModelProfile.model_validate(_json(root, profile_path))
    bindings = None
    if references is not None:
        adapter = TypeAdapter(dict[str, tuple[ReferenceBinding, str]])
        bindings = adapter.validate_python(_json(root, references))
    store = CandidateStore(root)
    source = LocalCreativeInput(store.root)
    batch = generate_batch(
        source,
        revision,
        content_hash,
        profile,
        _runtime(root),
        store,
        job_id=operation_id,
        shot_id=shot,
        references=bindings,
        reference_reader=source,
    )
    typer.echo(batch.model_dump_json())


@app.command()
def generate(
    revision: str,
    project_root: Root,
    expected_content_sha256: ContentHash,
    profile: Profile,
    shot: Annotated[str | None, typer.Option("--shot")] = None,
    references: References = None,
) -> None:
    """Generate a sequential batch or one explicitly selected shot."""
    with _command():
        job_id = f"job-{uuid4().hex}"
        typer.echo(job_id, err=True)
        _generate(
            revision, project_root, expected_content_sha256, profile, shot, references, job_id
        )


@app.command()
def resume(job: str, project_root: Root) -> None:
    """Resume verified pending shots in a saved job."""
    from ai_film_studio.image_provider.application.service import resume_batch
    from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
    from ai_film_studio.image_provider.infrastructure.storage import CandidateStore

    with _command():
        store = CandidateStore(project_root)
        source = LocalCreativeInput(store.root)
        batch = resume_batch(
            source,
            job,
            _runtime(project_root),
            store,
            reference_reader=source,
        )
        typer.echo(batch.model_dump_json())


@app.command()
def regenerate_shot(
    revision: str,
    shot: str,
    project_root: Root,
    expected_content_sha256: ContentHash,
    profile: Profile,
    operation_id: Annotated[str, typer.Option("--operation-id")],
    references: References = None,
) -> None:
    """Generate an alternate candidate under a new operation ID."""
    with _command():
        _generate(
            revision, project_root, expected_content_sha256, profile, shot, references, operation_id
        )


@app.command()
def inspect(candidate: str, project_root: Root) -> None:
    """Verify and display candidate evidence."""
    from ai_film_studio.image_provider.infrastructure.storage import CandidateStore

    with _command():
        typer.echo(CandidateStore(project_root).read(candidate).model_dump_json())


@app.command()
def approve(
    candidate: str,
    project_root: Root,
    expected_image_sha256: Annotated[str, typer.Option("--expected-image-sha256")],
    confirm: Annotated[bool, typer.Option("--confirm")] = False,
) -> None:
    """Record an explicit human approval for the exact candidate image."""
    from ai_film_studio.image_provider.application.review import approve_candidate
    from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    with _command():
        store = CandidateStore(project_root)
        coordinator = ResourceCoordinator(None)
        approval = approve_candidate(
            store,
            lambda: coordinator.project_lock(store.root),
            candidate,
            expected_image_sha256,
            confirmed=confirm,
        )
        typer.echo(approval.model_dump_json())


@app.command("export-bindings")
def export(
    revision: str,
    project_root: Root,
    expected_content_sha256: ContentHash,
    selection: Annotated[str, typer.Option("--selection")],
) -> None:
    """Export an explicit complete selection in source shot order."""
    from ai_film_studio.image_provider.application.review import export_bindings
    from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
    from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    with _command():
        selected = TypeAdapter(dict[str, tuple[str, str]]).validate_python(
            _json(project_root, selection)
        )
        store = CandidateStore(project_root)
        coordinator = ResourceCoordinator(None)
        manifest = export_bindings(
            LocalCreativeInput(store.root),
            store,
            lambda: coordinator.project_lock(store.root),
            revision,
            expected_content_sha256,
            selected,
        )
        typer.echo(manifest.model_dump_json())


@app.command()
def recover_resources(
    project_root: Root = Path("."),
    confirm_provider_restarted: Annotated[
        bool, typer.Option("--confirm-provider-restarted")
    ] = False,
) -> None:
    """Verify provider shutdown and archive unresolved resource evidence."""
    from ai_film_studio.image_provider.domain.errors import ImageProviderError

    with _command():
        if not confirm_provider_restarted:
            raise ImageProviderError("Explicit provider restart confirmation is required.")
        _runtime(project_root).recover(confirmed=True)
        typer.echo("Image resource recovery checks completed.")
