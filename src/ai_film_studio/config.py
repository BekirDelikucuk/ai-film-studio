"""Explicit immutable settings for the local film studio."""

import math
from pathlib import Path, PureWindowsPath
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ai_film_studio.domain.models import OutputProfile

_INVALID_COMPONENT_CHARS = frozenset('<>:"/\\|?*')


def _safe_directory_name(value: str) -> str:
    if (
        not value.strip()
        or value in (".", "..")
        or value.endswith((" ", "."))
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or any(char in _INVALID_COMPONENT_CHARS for char in value)
        or PureWindowsPath(value).is_reserved()
    ):
        raise ValueError("Expected a safe single directory name.")

    return value


def _local_absolute_path(value: Path) -> Path:
    if (
        not value.is_absolute()
        or value.drive.startswith("\\\\")
        or str(value).startswith(("\\\\", "//"))
        or ".." in value.parts
    ):
        raise ValueError("Expected an absolute local path without traversal.")

    for component in value.parts[1:]:
        _safe_directory_name(component)

    return value


class ToolSettings(BaseModel):
    """Trusted local executable selection."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
    )

    ffmpeg_path: Path | None = None
    ffprobe_path: Path | None = None

    @field_validator(
        "ffmpeg_path",
        "ffprobe_path",
    )
    @classmethod
    def validate_executable_path(
        cls,
        value: Path | None,
    ) -> Path | None:
        if value is None:
            return None

        return _local_absolute_path(value)


class TimeoutSettings(BaseModel):
    """Positive finite limits for individual local operations."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
    )

    probe_seconds: float = Field(
        default=120.0,
        gt=0,
        allow_inf_nan=False,
    )

    decode_seconds: float = Field(
        default=120.0,
        gt=0,
        allow_inf_nan=False,
    )

    render_seconds: float = Field(
        default=120.0,
        gt=0,
        allow_inf_nan=False,
    )

    composition_seconds: float = Field(
        default=120.0,
        gt=0,
        allow_inf_nan=False,
    )

    @field_validator(
        "probe_seconds",
        "decode_seconds",
        "render_seconds",
        "composition_seconds",
        mode="before",
    )
    @classmethod
    def validate_timeout(
        cls,
        value: object,
    ) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Timeout must be a positive finite number.")

        try:
            seconds = float(value)

        except OverflowError as exc:
            raise ValueError("Timeout exceeds supported numeric range.") from exc

        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Timeout must be a positive finite number.")

        return seconds


class ApplicationSettings(BaseModel):
    """Pure settings for one explicitly selected local project."""

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
    )

    project_root: Path

    asset_directory: str = "assets"
    output_directory: str = "output"
    cache_directory: str = ".cache"

    tools: ToolSettings = Field(
        default_factory=ToolSettings,
    )

    timeouts: TimeoutSettings = Field(
        default_factory=TimeoutSettings,
    )

    profile: OutputProfile = Field(
        default_factory=OutputProfile,
    )

    @field_validator("project_root")
    @classmethod
    def validate_project_root(
        cls,
        value: Path,
    ) -> Path:
        return _local_absolute_path(value)

    @field_validator(
        "asset_directory",
        "output_directory",
        "cache_directory",
    )
    @classmethod
    def validate_directory_name(
        cls,
        value: str,
    ) -> str:
        return _safe_directory_name(value)

    @field_validator("profile")
    @classmethod
    def revalidate_profile(
        cls,
        value: OutputProfile,
    ) -> OutputProfile:
        return OutputProfile.model_validate(value.model_dump())

    @model_validator(mode="after")
    def validate_distinct_directories(self) -> Self:
        names = (
            self.asset_directory,
            self.output_directory,
            self.cache_directory,
        )

        if len({name.casefold() for name in names}) != 3:
            raise ValueError("Asset, output and cache directories must be distinct.")

        return self

    @property
    def asset_root(self) -> Path:
        return self.project_root / self.asset_directory

    @property
    def output_root(self) -> Path:
        return self.project_root / self.output_directory

    @property
    def cache_root(self) -> Path:
        return self.project_root / self.cache_directory

    @property
    def jobs_root(self) -> Path:
        return self.cache_root / "jobs"
