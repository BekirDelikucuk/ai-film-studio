"""Persistent domain models for render jobs and artifacts."""

import re
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ai_film_studio.domain.enums import RenderStatus

SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")

DURATION_QUANTUM = Decimal("0.000000000001")

FPS = 24


def _nonblank(value: str) -> str:
    """Require meaningful text without modifying its identity."""

    if not value.strip():
        raise ValueError("Value must not be blank.")

    return value


def _sha256(value: str) -> str:
    """Require a canonical lowercase SHA-256 digest."""

    if SHA256_PATTERN.fullmatch(value) is None:
        raise ValueError("Expected a lowercase SHA-256 digest.")

    return value


def _utc_timestamp(value: datetime) -> datetime:
    """Require timezone-aware timestamps normalized to UTC."""

    if not isinstance(value, datetime):
        raise ValueError("Expected a datetime instance.")

    try:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware.")

        return value.astimezone(UTC)

    except (ValueError, OverflowError) as exc:
        raise ValueError("Invalid timezone-aware timestamp.") from exc


def _parse_timestamp(value: object) -> datetime:
    """Accept explicit ISO 8601 timestamps or datetime instances."""

    if isinstance(value, datetime):
        return _utc_timestamp(value)

    if isinstance(value, str):
        pattern = (
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
            r"T[0-9]{2}:[0-9]{2}:[0-9]{2}"
            r"(?:\.[0-9]{1,6})?"
            r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
        )

        if re.fullmatch(pattern, value) is None:
            raise ValueError("Expected an ISO 8601 timestamp with timezone.")

        try:
            parsed = datetime.fromisoformat(value)

        except ValueError as exc:
            raise ValueError("Invalid ISO 8601 timestamp.") from exc

        return _utc_timestamp(parsed)

    raise ValueError("Expected a datetime or ISO 8601 timestamp.")


def canonical_duration(
    frame_count: int,
) -> Decimal:
    """Calculate deterministic duration metadata at 24 FPS."""

    if type(frame_count) is not int or frame_count <= 0:
        raise ValueError("Frame count must be a positive integer.")

    with localcontext() as context:
        context.prec = max(
            40,
            len(str(frame_count)) + 20,
        )

        return (Decimal(frame_count) / Decimal(FPS)).quantize(
            DURATION_QUANTUM,
            rounding=ROUND_HALF_EVEN,
        )


class RenderArtifact(BaseModel):
    """Persistent metadata for one rendered shot artifact."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
    )

    shot_id: str
    cache_key: str
    file_path: str
    file_hash: str

    frame_count: int = Field(gt=0)
    duration_seconds: Decimal = Field(gt=0)

    file_size_bytes: int = Field(gt=0)

    renderer_version: str
    ffmpeg_version: str

    created_at: datetime

    @field_validator(
        "shot_id",
        "file_path",
        "renderer_version",
        "ffmpeg_version",
    )
    @classmethod
    def validate_required_text(
        cls,
        value: str,
    ) -> str:

        return _nonblank(value)

    @field_validator("cache_key", "file_hash")
    @classmethod
    def validate_hash(
        cls,
        value: str,
    ) -> str:

        return _sha256(value)

    @field_validator(
        "duration_seconds",
        mode="before",
    )
    @classmethod
    def validate_duration_type(
        cls,
        value: object,
    ) -> Decimal:

        if isinstance(value, Decimal):
            return value

        if isinstance(value, str) and re.fullmatch(
            r"[0-9]+(?:\.[0-9]+)?",
            value,
        ):
            return Decimal(value)

        raise ValueError("Duration must be Decimal or a decimal string.")

    @field_validator("duration_seconds")
    @classmethod
    def normalize_duration(
        cls,
        value: Decimal,
    ) -> Decimal:

        if not value.is_finite():
            raise ValueError("Duration must be finite.")

        with localcontext() as context:
            context.prec = max(
                40,
                len(value.as_tuple().digits) + 20,
                value.adjusted() + 20,
            )

            normalized = value.quantize(
                DURATION_QUANTUM,
                rounding=ROUND_HALF_EVEN,
            )

        if normalized != value:
            raise ValueError("Duration exceeds supported decimal precision.")

        return normalized

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: object) -> datetime:
        return _parse_timestamp(value)

    @model_validator(mode="after")
    def validate_timing(self) -> Self:

        if self.duration_seconds != canonical_duration(self.frame_count):
            raise ValueError("Artifact duration does not match frame count.")

        return self


_ACTIVE_TRANSITIONS: dict[
    RenderStatus,
    frozenset[RenderStatus],
] = {
    RenderStatus.PENDING: frozenset(
        {
            RenderStatus.VALIDATING,
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }
    ),
    RenderStatus.VALIDATING: frozenset(
        {
            RenderStatus.RENDERING,
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }
    ),
    RenderStatus.RENDERING: frozenset(
        {
            RenderStatus.COMPOSING,
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }
    ),
    RenderStatus.COMPOSING: frozenset(
        {
            RenderStatus.VERIFYING,
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }
    ),
    RenderStatus.VERIFYING: frozenset(
        {
            RenderStatus.COMPLETED,
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }
    ),
}


class RenderJob(BaseModel):
    """Immutable persistent state of a rendering operation."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
    )

    schema_version: Literal["1.0"]

    job_id: str
    storyboard_id: str
    storyboard_hash: str

    status: RenderStatus

    created_at: datetime
    updated_at: datetime

    completed_shots: tuple[str, ...] = ()

    failed_shot_id: str | None = None

    output_path: str

    error_message: str | None = None

    artifacts: tuple[RenderArtifact, ...] = ()

    @field_validator(
        "job_id",
        "storyboard_id",
        "output_path",
    )
    @classmethod
    def validate_required_text(
        cls,
        value: str,
    ) -> str:

        return _nonblank(value)

    @field_validator("storyboard_hash")
    @classmethod
    def validate_storyboard_hash(
        cls,
        value: str,
    ) -> str:

        return _sha256(value)

    @field_validator(
        "failed_shot_id",
        "error_message",
    )
    @classmethod
    def validate_optional_text(
        cls,
        value: str | None,
    ) -> str | None:

        if value is not None:
            return _nonblank(value)

        return None

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(
        cls,
        value: object,
    ) -> RenderStatus:

        if isinstance(value, RenderStatus):
            return value

        if isinstance(value, str):
            return RenderStatus(value)

        raise ValueError("Expected a valid render status.")

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamp(cls, value: object) -> datetime:
        return _parse_timestamp(value)

    @field_validator(
        "completed_shots",
        "artifacts",
        mode="before",
    )
    @classmethod
    def normalize_collections(
        cls,
        value: object,
    ) -> object:

        if isinstance(value, list):
            return tuple(value)

        return value

    @field_validator("completed_shots")
    @classmethod
    def validate_completed_shots(
        cls,
        value: tuple[str, ...],
    ) -> tuple[str, ...]:

        for shot_id in value:
            _nonblank(shot_id)

        if len(set(value)) != len(value):
            raise ValueError("Duplicate completed shot identifier.")

        return value

    @model_validator(mode="after")
    def validate_job_consistency(self) -> Self:

        if self.updated_at < self.created_at:
            raise ValueError("Updated timestamp precedes creation.")

        artifact_ids = tuple(artifact.shot_id for artifact in self.artifacts)

        if len(set(artifact_ids)) != len(artifact_ids):
            raise ValueError("Duplicate artifact shot identifier.")

        if set(artifact_ids) != set(self.completed_shots):
            raise ValueError("Completed shots and artifact records disagree.")

        if self.status == RenderStatus.FAILED:
            if self.error_message is None:
                raise ValueError("Failed jobs require an error message.")

        elif self.failed_shot_id is not None:
            raise ValueError("Only failed jobs may identify a failed shot.")

        if (
            self.status
            not in {
                RenderStatus.FAILED,
                RenderStatus.CANCELLED,
            }
            and self.error_message is not None
        ):
            raise ValueError("Unexpected error message for job status.")

        if self.failed_shot_id in self.completed_shots:
            raise ValueError("Failed shot cannot be marked complete.")

        if self.status == RenderStatus.PENDING and self.artifacts:
            raise ValueError("Pending jobs cannot contain completed artifacts.")

        if (
            self.status
            in {
                RenderStatus.COMPOSING,
                RenderStatus.VERIFYING,
                RenderStatus.COMPLETED,
            }
            and not self.artifacts
        ):
            raise ValueError("Job status requires completed artifacts.")

        return self

    @property
    def completed_shot_count(self) -> int:
        """Return the number of recorded completed shots."""

        return len(self.completed_shots)

    @property
    def completed_frame_count(self) -> int:
        """Return recorded frames across completed artifacts."""

        return sum(artifact.frame_count for artifact in self.artifacts)

    @property
    def is_terminal(self) -> bool:
        """Return whether the normal execution lifecycle ended."""

        return self.status in {
            RenderStatus.COMPLETED,
            RenderStatus.FAILED,
            RenderStatus.CANCELLED,
        }

    def transition(
        self,
        status: RenderStatus,
        *,
        updated_at: datetime,
        error_message: str | None = None,
        failed_shot_id: str | None = None,
    ) -> Self:
        """Return a validated job in the requested next state."""

        if not isinstance(status, RenderStatus):
            raise ValueError("Expected a RenderStatus instance.")

        allowed = _ACTIVE_TRANSITIONS.get(
            self.status,
            frozenset(),
        )

        if status not in allowed:
            raise ValueError(
                f"Invalid render status transition: {self.status.value} -> {status.value}"
            )

        timestamp = _utc_timestamp(updated_at)

        if timestamp < self.updated_at:
            raise ValueError("Job transition timestamp moved backwards.")

        data = self.model_dump()

        data.update(
            status=status,
            updated_at=timestamp,
            error_message=error_message,
            failed_shot_id=failed_shot_id,
        )

        return type(self).model_validate(data)

    def record_artifact(
        self,
        artifact: RenderArtifact,
        *,
        updated_at: datetime,
    ) -> Self:
        """Record a completed artifact in a new validated job."""

        if self.status != RenderStatus.RENDERING:
            raise ValueError("Artifacts may only be recorded while rendering.")

        if not isinstance(artifact, RenderArtifact):
            raise ValueError("Expected a RenderArtifact instance.")

        if artifact.shot_id in self.completed_shots:
            raise ValueError("Shot artifact already recorded.")

        timestamp = _utc_timestamp(updated_at)

        if timestamp < self.updated_at:
            raise ValueError("Artifact record timestamp moved backwards.")

        data = self.model_dump()

        data.update(
            completed_shots=(
                *self.completed_shots,
                artifact.shot_id,
            ),
            artifacts=(
                *self.artifacts,
                artifact,
            ),
            updated_at=timestamp,
        )

        return type(self).model_validate(data)
