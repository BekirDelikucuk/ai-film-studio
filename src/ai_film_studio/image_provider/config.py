"""Local image generation admission defaults."""

from pydantic import Field

from ai_film_studio.image_provider.domain.models import ImageDocument

DISK_MIN_BYTES = 2 * 1024**3


class ImageSettings(ImageDocument):
    port: int = Field(default=8188, ge=1, le=65535)
    min_ram_mib: int = Field(default=8192, ge=5120)
    min_commit_bytes: int = Field(default=12 * 1024**3, ge=7808 * 1024**2)
    min_gpu_free_mib: int = Field(default=3400, ge=3400)
    max_temperature_c: int = Field(default=88, ge=1, le=88)
    min_running_commit_bytes: int = Field(default=512 * 1024**2, ge=512 * 1024**2)
    startup_timeout_seconds: float = Field(default=180, gt=0, le=180)
    generation_timeout_seconds: float = Field(default=900, gt=0, le=900)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}"
