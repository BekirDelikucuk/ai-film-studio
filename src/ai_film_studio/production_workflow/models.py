"""Versioned production batch and checkpoint records."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ai_film_studio.domain.models import OutputProfile
from ai_film_studio.image_provider.domain.models import RelativePath, RevisionId
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
)


class Template(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    name: Annotated[Prose, Field(min_length=1, max_length=160)]
    preparation_profile: Literal["single_revision"] = "single_revision"
    output_profile: OutputProfile = Field(default_factory=OutputProfile)

    def identity(self) -> str:
        return content_sha256(self)


class Binding(StoryboardDocument):
    image_export_id: SafeIdentifier
    speech_job_id: SafeIdentifier
    speech_approvals_path: RelativePath
    speech_approvals_sha256: Sha256


class EpisodeInput(StoryboardDocument):
    episode_id: SafeIdentifier
    revision_id: RevisionId
    content_sha256: Sha256
    binding: Binding | None = None


class BatchPlan(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    template_sha256: Sha256
    episodes: tuple[EpisodeInput, ...] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def unique_episodes(self) -> Self:
        if len({entry.episode_id for entry in self.episodes}) != len(self.episodes):
            raise ValueError("Batch episode identities must be distinct.")
        return self

    def identity(self) -> str:
        return content_sha256(self)


class Preparation(StoryboardDocument):
    assembly_sha256: Sha256
    assembly_document_sha256: Sha256
    storyboard_sha256: Sha256
    asset_sha256: dict[RelativePath, Sha256] = Field(min_length=1, max_length=48)


class EpisodeState(StoryboardDocument):
    episode_id: SafeIdentifier
    status: Literal["pending", "waiting", "preparing", "prepared", "failed"] = "pending"
    reason: SafeIdentifier | None = None
    binding: Binding | None = None
    preparation: Preparation | None = None

    @model_validator(mode="after")
    def valid_checkpoint(self) -> Self:
        if self.status in {"preparing", "prepared"} and self.binding is None:
            raise ValueError("Started preparation requires pinned inputs.")
        if self.status == "prepared" and self.preparation is None:
            raise ValueError("Prepared episode requires receipt.")
        if (self.status in {"failed", "waiting"}) != (self.reason is not None):
            raise ValueError("Waiting and failed state require a reason.")
        return self


class BatchState(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    batch_sha256: Sha256
    episodes: tuple[EpisodeState, ...] = Field(min_length=1, max_length=24)
