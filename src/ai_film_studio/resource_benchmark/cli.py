"""Run bounded resource measurements and benchmark workloads."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import typer

from ai_film_studio.domain.errors import FilmStudioError
from ai_film_studio.image_provider.application.service import generate_batch
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.runtime import ManagedRuntime
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.image_provider.infrastructure.windows_backend import WindowsBackend
from ai_film_studio.image_provider.interfaces.cli import _runtime
from ai_film_studio.infrastructure.windows_telemetry import sample
from ai_film_studio.interfaces.cli_errors import safe_error_text
from ai_film_studio.motion_benchmark.runner import MotionBackend, run_motion
from ai_film_studio.resource_benchmark.policy import workload_settings
from ai_film_studio.resource_benchmark.runner import benchmark, render_comparison
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

app = typer.Typer(no_args_is_help=True)
resources = typer.Typer(no_args_is_help=True)
app.add_typer(resources, name="resources")
Root = Annotated[Path, typer.Option("--project-root")]
Ram = Annotated[int | None, typer.Option("--min-ram-mib")]
Commit = Annotated[int | None, typer.Option("--min-commit-bytes")]
OptIn = Annotated[bool, typer.Option("--live-inference")]
REVIEWED_MOTION_NODES = "548b53a916f2150198dd18c41ba347bf41520fcc36306b8614076659b8b04980"


@contextmanager
def _command() -> Iterator[None]:
    try:
        yield
    except (FilmStudioError, ImageProviderError, OSError, ValueError) as exc:
        typer.echo(f"ERROR [BENCHMARK_FAILURE] {safe_error_text(exc)}", err=True)
        raise typer.Exit(1) from exc


def _print_report(path: Path, report: dict[str, object]) -> None:
    typer.echo(canonical_json({"report": str(path), "outcome": report["outcome"]}).decode("utf-8"))
    if report["outcome"] != "completed":
        raise typer.Exit(130 if report["outcome"] == "interrupted" else 1)


@resources.command("sample")
def sample_command(project_root: Root, gpu: Annotated[bool, typer.Option("--gpu")] = False) -> None:
    """Read local telemetry without starting a workload."""
    with _command():
        project = ProjectStorage(project_root.absolute())
        typer.echo(canonical_json(sample(project.root, gpu=gpu)).decode("utf-8"))


@resources.command("render")
def render_command(project_root: Root) -> None:
    """Compare verified cold and warm CPU renders in a disposable benchmark project."""
    with _command():
        project = ProjectStorage(project_root.absolute())
        _print_report(
            *benchmark(
                project, "render", None, lambda: sample(project.root, gpu=False), render_comparison
            )
        )


def _gpu_benchmark(
    project: ProjectStorage,
    workload: str,
    runtime: ManagedRuntime,
    backend: WindowsBackend,
    operation: Callable[[Path, dict[str, object]], None],
    inputs: dict[str, object],
) -> None:
    def evidence() -> dict[str, object]:
        session = runtime.last_session
        readings = backend.samples
        summary = {
            f"min_{metric}": min(int(str(item[metric])) for item in readings)
            for metric in ("ram_mib", "commit_bytes", "gpu_free_mib", "disk_free_bytes")
            if readings
        }
        if readings:
            summary["max_gpu_temperature_c"] = max(
                int(str(item["gpu_temperature_c"])) for item in readings
            )
        provenance = runtime.provenance()
        provenance.pop("samples", None)
        return {
            "session": session.model_dump(mode="json") if session else None,
            "cleanup": "verified"
            if session and session.cleanup_verified
            else ("uncertain" if session else "not_started"),
            "samples": readings,
            "observed": summary,
            "provenance": provenance,
        }

    _print_report(
        *benchmark(
            project,
            workload,
            runtime.settings,
            lambda: sample(project.root, gpu=True, runtime_path=backend.paths.comfy),
            operation,
            inputs=inputs,
            evidence=evidence,
        )
    )


@resources.command()
def image(
    revision: str,
    shot: str,
    project_root: Root,
    profile: Annotated[str, typer.Option("--profile")],
    digest: Annotated[str, typer.Option("--expected-content-sha256")],
    live_inference: OptIn = False,
    min_ram_mib: Ram = None,
    min_commit_bytes: Commit = None,
) -> None:
    """Benchmark one approved still shot through managed ComfyUI."""
    if not live_inference:
        raise typer.BadParameter("Image benchmarks require --live-inference.")
    with _command():
        project = ProjectStorage(project_root.absolute())
        runtime = _runtime(
            project.root,
            configure=lambda settings: workload_settings(
                "image", settings, min_ram_mib=min_ram_mib, min_commit_bytes=min_commit_bytes
            ),
        )
        backend = runtime.backend
        assert isinstance(backend, WindowsBackend)
        selected = ModelProfile.model_validate(project.read_json(profile))
        job = f"benchmark-{uuid4().hex}"

        inputs: dict[str, object] = {
            "revision_id": revision,
            "shot_id": shot,
            "content_sha256": digest,
            "model_profile_sha256": selected.identity(),
            "job_id": job,
        }

        def run(_folder: Path, report: dict[str, object]) -> None:
            store = CandidateStore(project.root)
            batch = generate_batch(
                LocalCreativeInput(project.root),
                revision,
                digest,
                selected,
                runtime,
                store,
                job_id=job,
                shot_id=shot,
            )
            candidate = store.read(batch.shots[0].candidate_id)
            report["artifact"] = candidate.model_dump(mode="json")

        _gpu_benchmark(project, "image", runtime, backend, run, inputs)


@resources.command()
def motion(
    batch_id: str,
    approval_id: str,
    project_root: Root,
    base_directory: Annotated[str, typer.Option("--motion-base")],
    live_inference: OptIn = False,
    min_ram_mib: Ram = None,
    min_commit_bytes: Commit = None,
) -> None:
    """Benchmark the reviewed AnimateDiff workflow on an approved candidate."""
    if not live_inference:
        raise typer.BadParameter("Motion benchmarks require --live-inference.")
    with _command():
        project = ProjectStorage(project_root.absolute())
        base = project.resolve(base_directory)
        initial = _runtime(
            project.root,
            configure=lambda settings: workload_settings(
                "motion", settings, min_ram_mib=min_ram_mib, min_commit_bytes=min_commit_bytes
            ),
        )
        assert isinstance(initial.backend, WindowsBackend)
        backend = MotionBackend(base, initial.backend, REVIEWED_MOTION_NODES)
        runtime = ManagedRuntime(initial.state, backend, initial.settings)
        inputs: dict[str, object] = {
            "batch_id": batch_id,
            "approval_id": approval_id,
            "nodes_sha256": REVIEWED_MOTION_NODES,
        }

        def run(_folder: Path, report: dict[str, object]) -> None:
            store = CandidateStore(project.root)
            approved = store.read_approval(approval_id)
            candidate = store.read(approved.candidate_id)
            batch = store.load_batch(batch_id)
            matching = [
                shot
                for shot in batch.shots
                if shot.status == "complete"
                and shot.candidate_id == candidate.candidate_id
                and shot.request.identity() == candidate.request_sha256
            ]
            if len(matching) != 1 or (
                approved.revision_id,
                approved.content_sha256,
                approved.shot_id,
                approved.image_sha256,
            ) != (
                candidate.revision_id,
                candidate.content_sha256,
                candidate.shot_id,
                candidate.image_sha256,
            ):
                raise ValueError("Motion batch and candidate approval do not match.")
            LocalCreativeInput(project.root).read(candidate.revision_id, candidate.content_sha256)
            artifact = run_motion(
                runtime,
                batch.profile,
                matching[0].request,
                project.resolve(candidate.image_path),
                candidate.image_sha256,
            )
            artifact.pop("provenance", None)
            report["artifact"] = artifact

        _gpu_benchmark(project, "motion", runtime, backend, run, inputs)
