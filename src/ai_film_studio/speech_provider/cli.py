"""Lazy local speech commands."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated
from uuid import uuid4

import typer

if TYPE_CHECKING:
    from ai_film_studio.speech_provider.infrastructure.kokoro_runtime import KokoroRuntime
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]
Profile = Annotated[str, typer.Option("--profile")]


@contextmanager
def _errors() -> Iterator[None]:
    from ai_film_studio.interfaces.cli_errors import safe_error_text
    from ai_film_studio.storyboard.domain.errors import StoryboardError

    try:
        yield
    except (OSError, ValueError, StoryboardError) as exc:
        typer.echo(f"ERROR [SPEECH_FAILURE] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


def _runtime(project: "ProjectStorage", profile_path: str) -> "KokoroRuntime":
    from ai_film_studio.speech_provider.domain.models import RuntimeConfig
    from ai_film_studio.speech_provider.infrastructure.kokoro_runtime import KokoroRuntime
    from ai_film_studio.storyboard.infrastructure.resource_coordination import _inspect_local

    profile = RuntimeConfig.model_validate(project.read_json(profile_path))
    python, assets = Path(profile.python), Path(profile.assets)
    _inspect_local(python)
    _inspect_local(assets)
    return KokoroRuntime(python, assets, profile.digests, profile.voices, profile.packages)


@app.command()
def generate(
    revision: str,
    project_root: Root,
    expected_content_sha256: Annotated[str, typer.Option("--expected-content-sha256")],
    profile: Profile,
    assignments: Annotated[str, typer.Option("--assignments")],
) -> None:
    """Generate speech for an approved creative revision."""
    from ai_film_studio.speech_provider.application.jobs import create_job, run_job
    from ai_film_studio.speech_provider.domain.models import VoiceAssignments
    from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore
    from ai_film_studio.speech_provider.infrastructure.creative_input import read_approved_speech
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    with _errors():
        root = project_root.absolute()
        store = ClipStore(root)
        with ResourceCoordinator(None).project_lock(root):
            runtime = _runtime(store.storage, profile)
            source = read_approved_speech(root, revision, expected_content_sha256)
            voices = VoiceAssignments.model_validate(store.storage.read_json(assignments))
            job = create_job(
                f"job-{uuid4().hex}", source, voices, runtime.voices.keys(), runtime.identity()
            )
            store.save_job(job)
            typer.echo(job.job_id, err=True)
            typer.echo(run_job(job, store, runtime).model_dump_json())


@app.command()
def resume(job: str, project_root: Root, profile: Profile) -> None:
    """Verify the saved inputs and reuse all completed speech clips."""
    from ai_film_studio.speech_provider.application.jobs import create_job, run_job
    from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore
    from ai_film_studio.speech_provider.infrastructure.creative_input import read_approved_speech
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    with _errors():
        root = project_root.absolute()
        store = ClipStore(root)
        with ResourceCoordinator(None).project_lock(root):
            saved = store.load_job(job)
            source = read_approved_speech(root, saved.revision_id, saved.content_sha256)
            runtime = _runtime(store.storage, profile)
            current = create_job(
                job, source, saved.assignments, runtime.voices.keys(), runtime.identity()
            )
            if current != saved:
                raise ValueError("Speech job inputs differ from the saved checkpoint.")
            typer.echo(run_job(current, store, runtime).model_dump_json())


@app.command()
def inspect(job: str, project_root: Root) -> None:
    """Display the saved job and number of verified assets."""
    from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    with _errors():
        root = project_root.absolute()
        store = ClipStore(root)
        with ResourceCoordinator(None).project_lock(root):
            saved = store.load_job(job)
            count = sum(
                store.read(request.identity()) is not None
                for shot in saved.shots
                for request in shot.requests
            )
            typer.echo(f"{saved.model_dump_json()}\nVerified clips: {count}")
