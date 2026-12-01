"""Immutable reconciliation results for interrupted rendering."""

from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    field_validator,
    model_validator,
)

from ai_film_studio.domain.render_job import (
    SHA256_PATTERN,
    RenderArtifact,
)


class RecoveryState(BaseModel):
    """Describe verified reusable and pending storyboard shots.

    This result does not mutate the original render job.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        revalidate_instances="always",
    )

    previous_job_id: str | None = None

    storyboard_id: str
    storyboard_hash: str

    shot_ids: tuple[str, ...]
    reusable_artifacts: tuple[RenderArtifact, ...] = ()
    pending_shot_ids: tuple[str, ...] = ()

    @field_validator(
        "shot_ids",
        "reusable_artifacts",
        "pending_shot_ids",
        mode="before",
    )
    @classmethod
    def normalize_collections(cls, value: object) -> object:

        if isinstance(value, list):
            return tuple(value)

        return value

    @field_validator("previous_job_id")
    @classmethod
    def validate_previous_job_id(cls, value: str | None) -> str | None:

        if value is not None and not value.strip():
            raise ValueError("Previous job identifier must not be blank.")

        return value

    @field_validator("storyboard_id")
    @classmethod
    def validate_storyboard_id(cls, value: str) -> str:

        if not value.strip():
            raise ValueError("Storyboard identifier must not be blank.")

        return value

    @field_validator("storyboard_hash")
    @classmethod
    def validate_storyboard_hash(cls, value: str) -> str:

        if SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("Expected a lowercase storyboard SHA-256 digest.")

        return value

    @model_validator(mode="after")
    def validate_partition(self) -> Self:

        if not self.shot_ids:
            raise ValueError("Recovery requires at least one storyboard shot.")

        if any(not shot_id.strip() for shot_id in self.shot_ids):
            raise ValueError("Storyboard shot identifiers must not be blank.")

        all_ids = set(self.shot_ids)

        if len(all_ids) != len(self.shot_ids):
            raise ValueError("Duplicate storyboard shot identifier.")

        reusable_ids = tuple(artifact.shot_id for artifact in self.reusable_artifacts)

        reusable_set = set(reusable_ids)
        pending_set = set(self.pending_shot_ids)

        if len(reusable_set) != len(reusable_ids):
            raise ValueError("Duplicate reusable artifact identifier.")

        if len(pending_set) != len(self.pending_shot_ids):
            raise ValueError("Duplicate pending shot identifier.")

        if reusable_set & pending_set:
            raise ValueError("Reusable and pending shots overlap.")

        if reusable_set | pending_set != all_ids:
            raise ValueError("Recovery partition does not match storyboard.")

        expected_reusable_order = tuple(
            shot_id for shot_id in self.shot_ids if shot_id in reusable_set
        )

        expected_pending_order = tuple(
            shot_id for shot_id in self.shot_ids if shot_id in pending_set
        )

        if reusable_ids != expected_reusable_order:
            raise ValueError("Reusable artifacts are not in storyboard order.")

        if self.pending_shot_ids != expected_pending_order:
            raise ValueError("Pending shots are not in storyboard order.")

        return self

    @property
    def reusable_shot_ids(self) -> tuple[str, ...]:

        return tuple(artifact.shot_id for artifact in self.reusable_artifacts)

    @property
    def total_shot_count(self) -> int:

        return len(self.shot_ids)

    @property
    def reusable_shot_count(self) -> int:

        return len(self.reusable_artifacts)

    @property
    def pending_shot_count(self) -> int:

        return len(self.pending_shot_ids)

    @property
    def reusable_frame_count(self) -> int:

        return sum(artifact.frame_count for artifact in self.reusable_artifacts)

    @property
    def all_shots_reusable(self) -> bool:

        return not self.pending_shot_ids
