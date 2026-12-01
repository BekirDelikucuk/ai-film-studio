"""Persistent metadata for content-addressed shot artifacts."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ai_film_studio.domain.render_job import canonical_duration

_DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}")

_TIMESTAMP_PATTERN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


class CachedArtifactMetadata(BaseModel):
    """Immutable metadata independent of storyboard and shot IDs."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        revalidate_instances="always",
    )

    schema_version: Literal["1.0"]

    cache_key: str
    file_hash: str

    frame_count: int = Field(gt=0)
    file_size_bytes: int = Field(gt=0)

    renderer_version: str
    ffmpeg_version: str

    created_at: datetime

    @field_validator("cache_key", "file_hash")
    @classmethod
    def validate_digest(cls, value: str) -> str:
        """Require a canonical lowercase SHA-256 digest."""

        if _DIGEST_PATTERN.fullmatch(value) is None:
            raise ValueError("Expected lowercase SHA-256 digest.")

        return value

    @field_validator("renderer_version", "ffmpeg_version")
    @classmethod
    def validate_version(cls, value: str) -> str:
        """Reject blank implementation identities."""

        if not value.strip():
            raise ValueError("Version identity cannot be blank.")

        return value

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_timestamp(cls, value: object) -> datetime:
        """Parse explicit timezone-aware timestamps and normalize UTC."""

        if isinstance(value, datetime):
            timestamp = value

        elif isinstance(value, str):
            if _TIMESTAMP_PATTERN.fullmatch(value) is None:
                raise ValueError("Expected ISO 8601 timestamp with timezone.")

            timestamp = datetime.fromisoformat(value)

        else:
            raise ValueError("Expected a datetime or ISO 8601 timestamp.")

        try:
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Timestamp must include timezone information.")

            return timestamp.astimezone(UTC)

        except (OverflowError, ValueError) as exc:
            raise ValueError("Invalid timezone-aware timestamp.") from exc

    @property
    def duration_seconds(self) -> Decimal:
        """Derive canonical duration from the authoritative frame count."""

        return canonical_duration(self.frame_count)
