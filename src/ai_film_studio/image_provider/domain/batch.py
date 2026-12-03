"""Versioned batch checkpoints."""

from typing import Literal, Self

from pydantic import Field, model_validator

from ai_film_studio.image_provider.domain.models import (
    Identifier,
    ImageDocument,
    ImageRequest,
    RelativePath,
)
from ai_film_studio.image_provider.domain.profile import ModelProfile

BatchStatus = Literal["pending", "running", "complete", "failed", "uncertain"]


class BatchShot(ImageDocument):
    request: ImageRequest
    attempt_id: Identifier
    candidate_id: Identifier
    reference_approval_path: RelativePath | None = None
    status: BatchStatus = "pending"

    @model_validator(mode="after")
    def check_reference(self) -> Self:
        if (self.request.reference is None) != (self.reference_approval_path is None):
            raise ValueError("Reference and reference approval must be paired.")
        return self


class ImageBatch(ImageDocument):
    schema_version: Literal["1.0"] = "1.0"
    job_id: Identifier
    profile: ModelProfile
    shots: list[BatchShot] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def check_identity(self) -> Self:
        first = self.shots[0].request
        for values in (
            {shot.request.shot_id for shot in self.shots},
            {shot.attempt_id for shot in self.shots},
            {shot.candidate_id for shot in self.shots},
        ):
            if len(values) != len(self.shots):
                raise ValueError("Batch identities must be unique.")
        profile_hash = self.profile.identity()
        for shot in self.shots:
            request = shot.request
            if (
                request.revision_id != first.revision_id
                or request.content_sha256 != first.content_sha256
                or request.creative_approval_id != first.creative_approval_id
                or request.model_profile_sha256 != profile_hash
            ):
                raise ValueError("Inconsistent batch request identity.")
        return self
