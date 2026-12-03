"""Manage immutable reusable character and location profiles."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True)
Root = Annotated[Path, typer.Option("--project-root")]


@contextmanager
def _operation(root: Path) -> Iterator[None]:
    from ai_film_studio.image_provider.domain.errors import ImageProviderError
    from ai_film_studio.interfaces.cli_errors import safe_error_text
    from ai_film_studio.storyboard.domain.errors import StoryboardError
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

    try:
        with ResourceCoordinator(None).project_lock(root.absolute()):
            yield
    except (OSError, ValueError, StoryboardError, ImageProviderError) as exc:
        typer.echo(f"ERROR [REGISTRY_FAILURE] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


@app.command("import-profile")
def import_command(
    registry_id: str,
    entity_id: str,
    revision: str,
    project_root: Root,
    kind: Annotated[str, typer.Option("--kind")],
    expected_content_sha256: Annotated[str, typer.Option("--expected-content-sha256")],
) -> None:
    """Import descriptive metadata from an approved creative revision."""
    from ai_film_studio.registry.service import import_profile
    from ai_film_studio.registry.storage import RegistryStore

    with _operation(project_root):
        store = RegistryStore(project_root.absolute())
        record = import_profile(
            store.project.root, revision, expected_content_sha256, kind, entity_id, registry_id
        )
        if store.revisions(record.registry_id):
            raise ValueError("Registry ID already exists. Use revise for a new version.")
        typer.echo(store.publish(record))


def _publish(root: Path, record_path: str, base: str | None, confirm_reuse: bool) -> None:
    from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
    from ai_film_studio.registry.models import RegistryRecord, Selection
    from ai_film_studio.registry.storage import RegistryStore

    with _operation(root):
        store = RegistryStore(root.absolute())
        record = RegistryRecord.model_validate(store.project.read_json(record_path))
        if record.source:
            approved = LocalCreativeInput(store.project.root).read(
                record.source.revision_id, record.source.content_sha256
            )
            if approved.approval.approval_id != record.source.approval_id:
                raise ValueError("Registry source approval mismatch.")
        if base is None:
            if store.revisions(record.registry_id):
                raise ValueError("Registry ID already exists. Use revise for a new version.")
        else:
            previous = store.read(Selection(registry_id=record.registry_id, revision_sha256=base))
            if type(previous.profile) is not type(record.profile):
                raise ValueError("A registry ID cannot change between character and location.")
            if previous.source != record.source:
                raise ValueError("A registry revision must preserve its import lineage.")
        if (record.reference or record.voice) and not confirm_reuse:
            raise ValueError("Reusable reference and voice grants require --confirm-reuse.")
        if record.reference:
            LocalCreativeInput(store.project.root).read_reference(
                record.reference.binding, record.reference.approval_path
            )
        typer.echo(store.publish(record))


@app.command()
def create(
    record: str,
    project_root: Root,
    confirm_reuse: Annotated[bool, typer.Option("--confirm-reuse")] = False,
) -> None:
    """Create a registry record from local JSON."""
    _publish(project_root, record, None, confirm_reuse)


@app.command()
def revise(
    record: str,
    project_root: Root,
    base: Annotated[str, typer.Option("--base")],
    confirm_reuse: Annotated[bool, typer.Option("--confirm-reuse")] = False,
) -> None:
    """Publish an immutable revision from an explicitly selected base."""
    _publish(project_root, record, base, confirm_reuse)


@app.command()
def inspect(
    registry_id: str,
    project_root: Root,
    revision: Annotated[str | None, typer.Option("--revision")] = None,
) -> None:
    """List or verify saved profile revisions."""
    from ai_film_studio.registry.models import Selection
    from ai_film_studio.registry.storage import RegistryStore

    with _operation(project_root):
        store = RegistryStore(project_root.absolute())
        if revision is None:
            for digest in store.revisions(registry_id):
                typer.echo(digest)
        else:
            typer.echo(
                store.read(
                    Selection(registry_id=registry_id, revision_sha256=revision)
                ).model_dump_json()
            )


@app.command()
def snapshot(selection: str, project_root: Root) -> None:
    """Publish an immutable selection for episode-local identifiers."""
    from ai_film_studio.registry.models import EpisodeSelection
    from ai_film_studio.registry.service import prepare_snapshot
    from ai_film_studio.registry.storage import RegistryStore

    with _operation(project_root):
        store = RegistryStore(project_root.absolute())
        chosen = EpisodeSelection.model_validate(store.project.read_json(selection))
        result = prepare_snapshot(
            store, chosen.characters, chosen.locations, chosen.voice_runtime_sha256
        )
        typer.echo(store.publish_snapshot(result))
