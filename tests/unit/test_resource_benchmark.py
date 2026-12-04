from pathlib import Path

import pytest
from typer.testing import CliRunner

from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.infrastructure.windows_telemetry import Telemetry, sample
from ai_film_studio.resource_benchmark.cli import app
from ai_film_studio.resource_benchmark.policy import admission, workload_settings
from ai_film_studio.resource_benchmark.runner import benchmark
from ai_film_studio.storyboard.domain.errors import ResourceBusyError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage


def test_commit_override_uses_exact_bytes_and_preserves_other_checks() -> None:
    measured = 9_932_111_872
    sample = Telemetry(
        ram_mib=8192,
        commit_bytes=measured,
        gpu_free_mib=3500,
        gpu_temperature_c=50,
        disk_free_bytes=3 * 1024**3,
    )
    settings = workload_settings("motion", ImageSettings(), min_commit_bytes=measured)
    assert admission(sample, settings) == []
    strict = workload_settings("motion", ImageSettings(), min_commit_bytes=measured + 1)
    assert admission(sample, strict) == ["commit_bytes"]
    assert admission(sample.model_copy(update={"gpu_free_mib": None}), settings) == ["gpu_free_mib"]


def test_cpu_admission_needs_only_disk() -> None:
    assert admission(Telemetry(disk_free_bytes=3 * 1024**3), None) == []


def test_partial_telemetry_does_not_erase_other_metrics(tmp_path: Path) -> None:
    def command(argv: list[str], _root: Path) -> bytes:
        if argv[0] == "powershell.exe":
            return b'{"ram_mib":6400}'
        raise OSError("Unavailable")

    measured = sample(tmp_path, gpu=True, run=command)
    assert measured.ram_mib == 6400
    assert measured.commit_bytes is None
    assert measured.gpu_free_mib is None
    assert "commit_bytes" in measured.unavailable
    assert "gpu_free_mib" in measured.unavailable
    assert measured.disk_free_bytes is not None


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ResourceBusyError("busy"), "deferred"),
        (KeyboardInterrupt(), "interrupted"),
        (ValueError("fixture failed"), "failed"),
    ],
)
def test_reports_preserve_partial_artifacts_and_outcome(tmp_path: Path, error, expected) -> None:
    def run(folder, report):
        artifact = folder / "partial"
        artifact.touch()
        report["artifact"] = artifact.name
        raise error

    path, report = benchmark(
        ProjectStorage(tmp_path),
        "render",
        None,
        lambda: Telemetry(disk_free_bytes=3 * 1024**3),
        run,
    )
    assert report["outcome"] == expected
    assert path.is_file() and (path.parent / "partial").is_file()


def test_low_memory_defers_before_operation(tmp_path: Path) -> None:
    def run(*_):
        pytest.fail("Benchmark admitted despite missing resource readings.")

    path, report = benchmark(
        ProjectStorage(tmp_path),
        "image",
        ImageSettings(),
        Telemetry,
        run,
        inputs={"shot_id": "shot-001"},
    )
    assert report["outcome"] == "deferred"
    assert "commit_bytes" in report["admission_reasons"]
    assert '"shot_id":"shot-001"' in path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "command",
    [
        [
            "image",
            "rev",
            "shot",
            "--profile",
            "profile.json",
            "--expected-content-sha256",
            "a" * 64,
        ],
        ["motion", "batch", "approval", "--motion-base", "motion"],
    ],
)
def test_gpu_benchmarks_require_explicit_opt_in(tmp_path: Path, command: list[str]) -> None:
    result = CliRunner().invoke(app, ["resources", *command, "--project-root", str(tmp_path)])
    assert result.exit_code == 2
    assert "require --live-inference" in result.output
