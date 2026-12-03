import pytest
from PIL import Image

from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.runtime_identity import RuntimePaths
from ai_film_studio.image_provider.infrastructure.windows_backend import WindowsBackend
from ai_film_studio.motion_benchmark.frames import verify_frames
from ai_film_studio.motion_benchmark.runner import (
    MotionBackend,
    MotionRetrySettings,
    validate_frame_inventory,
)
from ai_film_studio.motion_benchmark.workflow import build_motion_workflow


def test_workflow_pins_bounded_img2img_and_local_source():
    workflow = build_motion_workflow("Observatory", "low quality")
    assert workflow["3"]["inputs"]["image"] == "approved-shot.png"
    assert workflow["4"]["inputs"]["width"] == 512
    assert workflow["6"]["inputs"]["amount"] == 24
    assert workflow["9"]["inputs"]["context_length"] == 8
    assert workflow["10"]["inputs"]["model_name"] == "mm_sd_v15_v2.ckpt"
    assert workflow["11"]["inputs"]["denoise"] == 0.35
    assert workflow["13"]["class_type"] == "SaveImage"


def test_frame_validation_rejects_wrong_count_and_dimensions(tmp_path):
    first = tmp_path / "motion-benchmark_00001_.png"
    Image.new("RGB", (512, 288)).save(first)
    with pytest.raises(ValueError, match="24 ordered frames"):
        verify_frames(tmp_path)
    for index in range(2, 25):
        Image.new("RGB", (512, 288)).save(tmp_path / f"motion-benchmark_{index:05d}_.png")
    assert len(verify_frames(tmp_path)) == 24
    Image.new("RGB", (64, 64)).save(first)
    with pytest.raises(ValueError, match="dimensions"):
        verify_frames(tmp_path)


def test_motion_launch_uses_isolated_base_and_single_extension(tmp_path):
    paths = RuntimePaths(*(tmp_path for _ in range(4)))
    device = WindowsBackend(tmp_path, paths, ImageSettings())
    base = tmp_path / "experiment"
    motion = MotionBackend(base, device, "a" * 64)
    args = motion._launch_args(tmp_path / "attempt")
    assert args[args.index("--base-directory") + 1] == str(base)
    assert args[args.index("--whitelist-custom-nodes") + 1] == "ComfyUI-AnimateDiff-Evolved"
    assert "ComfyUI_IPAdapter_plus" not in args
    assert "--offline" in args


def test_motion_retry_lowers_only_explicit_initial_memory_settings():
    retry = MotionRetrySettings(min_ram_mib=6400, min_commit_bytes=9_932_111_872)
    baseline = ImageSettings()
    assert retry.min_commit_bytes < baseline.min_commit_bytes
    assert retry.min_running_commit_bytes == baseline.min_running_commit_bytes
    assert retry.min_gpu_free_mib == baseline.min_gpu_free_mib
    assert retry.max_temperature_c == baseline.max_temperature_c


def test_inventory_verifies_exact_order_while_allowing_additional_metadata():
    records = [
        {
            "filename": f"motion-benchmark_{index:05d}_.png",
            "subfolder": "",
            "type": "output",
            "optional_metadata": True,
        }
        for index in range(1, 25)
    ]
    validate_frame_inventory(records)
    with pytest.raises(ImageProviderError, match="position 1"):
        validate_frame_inventory(records[::-1])
