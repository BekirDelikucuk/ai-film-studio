"""Independent local Windows telemetry readings shared by resource workloads."""

import shutil
from collections.abc import Callable
from pathlib import Path

from pydantic import Field

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.runtime_identity import command
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.domain.validation import StoryboardDocument

MEMORY_QUERY = (
    "$m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory; "
    "@{ram_mib=[int64]$m.AvailableMBytes; "
    "commit_bytes=([int64]$m.CommitLimit-[int64]$m.CommittedBytes)} "
    "| ConvertTo-Json -Compress"
)
GPU_QUERY = (
    "nvidia-smi",
    "--query-gpu=memory.free,temperature.gpu",
    "--format=csv,noheader,nounits",
)


class Telemetry(StoryboardDocument):
    ram_mib: int | None = Field(default=None, ge=0)
    commit_bytes: int | None = Field(default=None, ge=0)
    gpu_free_mib: int | None = Field(default=None, ge=0)
    gpu_temperature_c: int | None = Field(default=None, ge=0, le=150)
    disk_free_bytes: int | None = Field(default=None, ge=0)
    unavailable: dict[str, str] = Field(default_factory=dict)


def gpu_values(raw: bytes) -> tuple[int, int]:
    lines = raw.decode("ascii").strip().splitlines()
    if len(lines) != 1:
        raise ValueError("Expected exactly one GPU telemetry row.")
    free, temperature = (int(value.strip()) for value in lines[0].split(","))
    return free, temperature


def sample(
    root: Path,
    *,
    gpu: bool,
    runtime_path: Path | None = None,
    run: Callable[[list[str], Path], bytes] = command,
) -> Telemetry:
    values: dict[str, object] = {}
    unavailable: dict[str, str] = {}
    try:
        raw = run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                '$ErrorActionPreference="Stop"; ' + MEMORY_QUERY,
            ],
            root,
        )
        memory = decode_json(raw)
        if not isinstance(memory, dict):
            raise ValueError("Expected Windows memory counters.")
        for metric in ("ram_mib", "commit_bytes"):
            value = memory.get(metric)
            if type(value) is int and value >= 0:
                values[metric] = value
            else:
                unavailable[metric] = "Windows memory counter unavailable."
    except (OSError, ImageProviderError, CreativeValidationError, ValueError):
        unavailable.update(
            dict.fromkeys(("ram_mib", "commit_bytes"), "Windows memory query failed.")
        )
    if gpu:
        try:
            free, temperature = gpu_values(run(list(GPU_QUERY), root))
            if free < 0 or not 0 <= temperature <= 150:
                raise ValueError("GPU reading out of range.")
            values.update(gpu_free_mib=free, gpu_temperature_c=temperature)
        except (OSError, ImageProviderError, ValueError):
            unavailable.update(
                dict.fromkeys(
                    ("gpu_free_mib", "gpu_temperature_c"), "NVIDIA telemetry unavailable."
                )
            )
    else:
        unavailable.update(
            dict.fromkeys(("gpu_free_mib", "gpu_temperature_c"), "GPU telemetry not requested.")
        )
    try:
        paths = (root, runtime_path) if runtime_path is not None else (root,)
        values["disk_free_bytes"] = min(shutil.disk_usage(path).free for path in paths)
    except OSError:
        unavailable["disk_free_bytes"] = "Disk capacity unavailable."
    return Telemetry.model_validate({**values, "unavailable": unavailable})
