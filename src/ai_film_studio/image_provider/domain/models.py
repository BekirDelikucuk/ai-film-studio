"""Strict image contracts, independent of provider transport."""

from datetime import datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from ai_film_studio.storyboard.application.content_identity import content_sha256

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,127}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
RevisionId = Annotated[str, StringConstraints(pattern=r"^rev-[a-f0-9]{32}$")]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=512)]


_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{prefix}{digit}" for prefix in ("COM", "LPT") for digit in "123456789¹²³"
}


def safe_path(value: object) -> object:
    if not isinstance(value, str):
        return value
    for part in value.split("/"):
        if (
            not part
            or part in {".", ".."}
            or part.endswith((" ", "."))
            or part.split(".")[0].rstrip().upper() in _RESERVED
            or any(c in part for c in '\\:<>"|?*')
            or any(ord(c) < 32 for c in part)
        ):
            raise ValueError("Unsafe project-relative path.")
    return value


def nonblank(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        raise ValueError("Text must not be blank.")
    return value


RelativePath = Annotated[ShortText, BeforeValidator(safe_path)]


class ImageDocument(BaseModel):
    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        revalidate_instances="always",
        allow_inf_nan=False,
        validate_default=True,
    )


def reject_bool(value: object) -> object:
    if isinstance(value, bool):
        raise ValueError("Boolean is not a numeric setting.")
    return value


class ReferenceBinding(ImageDocument):
    character_id: Identifier
    path: RelativePath
    sha256: Digest
    approval_id: Identifier
    scope: ShortText
    weight: float = Field(ge=0, le=1)
    weight_type: Literal["linear"]
    combine_embeds: Literal["concat"]
    embeds_scaling: Literal["V only"]
    start_at: Annotated[Literal[0], BeforeValidator(reject_bool)]
    end_at: Annotated[Literal[1], BeforeValidator(reject_bool)]


class ImageRequest(ImageDocument):
    schema_version: Literal["1.0"]
    revision_id: RevisionId
    content_sha256: Digest
    shot_id: Identifier
    creative_approval_id: Identifier
    model_profile_sha256: Digest
    prompt_policy_version: ShortText
    workflow_version: ShortText
    positive_prompt: Annotated[
        str, StringConstraints(min_length=1, max_length=16384), BeforeValidator(nonblank)
    ]
    negative_prompt: str = Field(max_length=16384)
    seed: int = Field(ge=0, le=2**64 - 1)
    width: Literal[1024]
    height: Literal[576]
    steps: int = Field(ge=1, le=50)
    cfg: float = Field(ge=1, le=15)
    sampler: Literal["dpmpp_2m"]
    scheduler: Literal["karras"]
    denoise: Annotated[Literal[1], BeforeValidator(reject_bool)]
    reference: ReferenceBinding | None

    def identity(self) -> str:
        return content_sha256(self)


class ImageCandidate(ImageDocument):
    schema_version: Literal["1.0"]
    revision_id: RevisionId
    content_sha256: Digest
    shot_id: Identifier
    candidate_id: Identifier
    attempt_id: Identifier
    request_sha256: Digest
    workflow_sha256: Digest
    image_path: RelativePath
    image_sha256: Digest
    size_bytes: int = Field(ge=1, le=33554432)
    width: Literal[1024]
    height: Literal[576]
    mode: Literal["RGB"]
    provenance_reference: RelativePath
    technical_status: Literal["verified"]


class ImageApproval(ImageDocument):
    schema_version: Literal["1.0"]
    revision_id: RevisionId
    content_sha256: Digest
    shot_id: Identifier
    approval_id: Identifier
    candidate_id: Identifier
    image_sha256: Digest
    approval_method: Literal["explicit_user_confirmation"]
    approved_at: datetime
    reviewer_note: str = Field(max_length=1000)

    @model_validator(mode="after")
    def validate_utc(self) -> Self:
        if self.approved_at.utcoffset() != timedelta(0):
            raise ValueError("Approval timestamp must be UTC.")
        return self


class ImageBinding(ImageDocument):
    shot_id: Identifier
    duration_frames: int = Field(ge=24, le=2880)
    camera_motion: Literal["static", "zoom_in", "zoom_out", "pan_left", "pan_right"]
    candidate_id: Identifier
    approval_id: Identifier
    image_path: RelativePath
    image_sha256: Digest


class ImageBindingManifest(ImageDocument):
    schema_version: Literal["1.0"]
    revision_id: RevisionId
    content_sha256: Digest
    creative_approval_id: Identifier
    export_id: Identifier
    shots: Annotated[
        tuple[ImageBinding, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(lambda v: tuple(v) if isinstance(v, list) else v),
    ]

    @model_validator(mode="after")
    def validate_unique_shots(self) -> Self:
        if len({shot.shot_id for shot in self.shots}) != len(self.shots):
            raise ValueError("Duplicate shot binding.")
        return self
