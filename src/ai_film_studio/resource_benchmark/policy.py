"""Scoped admission settings for benchmark workloads."""

from typing import Literal

from ai_film_studio.image_provider.config import DISK_MIN_BYTES, ImageSettings
from ai_film_studio.infrastructure.windows_telemetry import Telemetry
from ai_film_studio.motion_benchmark.runner import MotionRetrySettings

GpuWorkload = Literal["image", "motion"]


def workload_settings(
    workload: GpuWorkload,
    base: ImageSettings,
    *,
    min_ram_mib: int | None = None,
    min_commit_bytes: int | None = None,
) -> ImageSettings:
    data = base.model_dump()
    if min_ram_mib is not None:
        data["min_ram_mib"] = min_ram_mib
    if min_commit_bytes is not None:
        data["min_commit_bytes"] = min_commit_bytes
    model = MotionRetrySettings if workload == "motion" else ImageSettings
    return model.model_validate(data)


def admission(sample: Telemetry, settings: ImageSettings | None) -> list[str]:
    minimums = {"disk_free_bytes": DISK_MIN_BYTES}
    if settings is not None:
        minimums.update(
            ram_mib=settings.min_ram_mib,
            commit_bytes=max(settings.min_commit_bytes, settings.min_running_commit_bytes),
            gpu_free_mib=settings.min_gpu_free_mib,
        )
    readings = sample.model_dump()
    reasons = [
        metric
        for metric, minimum in minimums.items()
        if readings[metric] is None or readings[metric] < minimum
    ]
    if settings is not None and (
        sample.gpu_temperature_c is None or sample.gpu_temperature_c >= settings.max_temperature_c
    ):
        reasons.append("gpu_temperature_c")
    return reasons
