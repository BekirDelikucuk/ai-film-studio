"""Record local benchmark outcomes and compare verified renders."""

import wave
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path
from time import monotonic
from uuid import uuid4

from PIL import Image, ImageDraw

from ai_film_studio.bootstrap import build_render_dependencies
from ai_film_studio.config import ApplicationSettings
from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.errors import FilmStudioError
from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.domain.render_request import RenderRequest
from ai_film_studio.image_provider.config import DISK_MIN_BYTES, ImageSettings
from ai_film_studio.image_provider.domain.errors import GenerationNotStarted, ImageProviderError
from ai_film_studio.image_provider.infrastructure.runtime_identity import command
from ai_film_studio.infrastructure.windows_telemetry import Telemetry
from ai_film_studio.resource_benchmark.policy import admission
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.errors import ResourceBusyError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    _mkdir,
    archive_shared_json,
)


def benchmark(
    project: ProjectStorage,
    workload: str,
    settings: ImageSettings | None,
    collect: Callable[[], Telemetry],
    operation: Callable[[Path, dict[str, object]], None],
    *,
    inputs: dict[str, object] | None = None,
    evidence: Callable[[], dict[str, object]] | None = None,
) -> tuple[Path, dict[str, object]]:
    folder = project.resolve(f"output/resource-benchmarks/{uuid4().hex}")
    _mkdir(folder)
    started = datetime.now(UTC)
    before = collect()
    report: dict[str, object] = {
        "schema_version": "1.0",
        "workload": workload,
        "started_at": started.isoformat(),
        "thresholds": {
            "min_disk_free_bytes": DISK_MIN_BYTES,
            **(settings.model_dump(mode="json") if settings is not None else {}),
        },
        "start_sample": before.model_dump(mode="json"),
    }
    if inputs is not None:
        report["input"] = inputs
    reasons = admission(before, settings)
    clock = monotonic()
    try:
        if reasons:
            report.update(outcome="deferred", admission_reasons=reasons)
        else:
            operation(folder, report)
            report["outcome"] = "completed"
    except (GenerationNotStarted, ResourceBusyError) as exc:
        report.update(outcome="deferred", reason=str(exc))
    except KeyboardInterrupt:
        report.update(outcome="interrupted", reason="Benchmark interrupted.")
    except (FilmStudioError, ImageProviderError, OSError, ValueError) as exc:
        report.update(outcome="failed", reason=str(exc))
    report["elapsed_seconds"] = monotonic() - clock
    report["end_sample"] = collect().model_dump(mode="json")
    report["finished_at"] = datetime.now(UTC).isoformat()
    if evidence is not None:
        report["runtime_evidence"] = evidence()
    archive_shared_json(folder, "report.json", report)
    return folder / "report.json", report


def _sha(path: Path) -> str:
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def render_comparison(folder: Path, report: dict[str, object]) -> None:
    assets = folder / "assets"
    _mkdir(assets)
    for name, color in (("static", "#213855"), ("moving", "#7f4228")):
        image = Image.new("RGB", (640, 360), color)
        ImageDraw.Draw(image).rectangle((185, 75, 420, 285), fill="#d7bd77")
        image.save(assets / f"{name}.png")
    with wave.open(str(assets / "tone.wav"), "wb") as audio:
        audio.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
        audio.writeframes((b"\x00\x02" * 48 + b"\x00\xfe" * 48) * 500)
    storyboard = Storyboard(
        schema_version="1.0",
        storyboard_id="resource-benchmark",
        title="Resource benchmark",
        shots=(
            Shot(
                shot_id="static",
                duration_frames=24,
                image_path="assets/static.png",
                audio_path="assets/tone.wav",
            ),
            Shot(
                shot_id="moving",
                duration_frames=24,
                image_path="assets/moving.png",
                camera_motion=CameraMotion.ZOOM_IN,
            ),
        ),
    )
    settings = ApplicationSettings(project_root=folder)
    deps = build_render_dependencies(settings)
    tools = deps.inspection.executables
    report["input"] = {
        "storyboard_sha256": content_sha256(storyboard),
        "assets": {path.name: _sha(path) for path in sorted(assets.iterdir())},
        "profile": settings.profile.model_dump(mode="json"),
    }
    report["tools"] = {
        name: command([str(tool), "-version"], folder).decode("utf-8", "replace").splitlines()[0]
        for name, tool in (("ffmpeg", tools.ffmpeg), ("ffprobe", tools.ffprobe))
    }
    runs: list[dict[str, object]] = []
    timings = []
    report["runs"] = runs
    for mode in ("cold", "warm"):
        result = deps.render_service.render(
            RenderRequest(
                storyboard=storyboard, output_path=f"{mode}.mp4", profile=settings.profile
            )
        )
        output = Path(result.output_path)
        media = deps.inspection.probe.inspect(output, count_frames=True)
        video, sound = media.video_streams[0], media.audio_streams[0]
        expected_samples = storyboard.total_frames * settings.profile.audio_sample_rate // 24
        if (
            video.counted_frame_count != storyboard.total_frames
            or (video.width, video.height) != (settings.profile.width, settings.profile.height)
            or sound.duration_ts != expected_samples
            or sound.sample_rate != settings.profile.audio_sample_rate
        ):
            raise ValueError("Render comparison output differs from the expected media profile.")
        expected_hits = 0 if mode == "cold" else storyboard.shot_count
        if result.cache_hits != expected_hits:
            raise ValueError("Render cache reuse differs from the comparison scenario.")
        timings.append(result.elapsed_seconds)
        runs.append(
            {
                "mode": mode,
                "elapsed_seconds": result.elapsed_seconds,
                "cache_hits": result.cache_hits,
                "rendered_shots": result.rendered_shots,
                "frames": video.counted_frame_count,
                "width": video.width,
                "height": video.height,
                "audio_samples_per_channel": sound.duration_ts,
                "artifact": output.relative_to(folder).as_posix(),
                "sha256": _sha(output),
            }
        )
    report["comparison"] = {
        "warm_faster": timings[1] < timings[0],
        "seconds_saved": timings[0] - timings[1],
        "byte_identical": runs[0]["sha256"] == runs[1]["sha256"],
    }
