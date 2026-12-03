"""Immutable identity of a locally installed model profile."""

from typing import Annotated, Literal

from pydantic import StringConstraints, field_validator

from ai_film_studio.image_provider.domain.models import (
    Digest,
    Identifier,
    ImageDocument,
    RelativePath,
)
from ai_film_studio.storyboard.application.content_identity import content_sha256

Commit = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40}$")]


class ModelFile(ImageDocument):
    name: RelativePath
    sha256: Digest

    @field_validator("name")
    @classmethod
    def flat_name(cls, value: str) -> str:
        if "/" in value or not value.endswith(".safetensors"):
            raise ValueError("Expected a flat safetensors model filename.")
        return value


class ModelProfile(ImageDocument):
    schema_version: Literal["1.0"]
    profile_id: Identifier
    runtime_commit: Commit
    runtime_config_sha256: Digest
    package_inventory_sha256: Digest
    adapter_commit: Commit
    adapter_source_sha256: Digest
    checkpoint: ModelFile
    vae: ModelFile
    adapter: ModelFile
    encoder: ModelFile
    width: Literal[1024] = 1024
    height: Literal[576] = 576
    sampler: Literal["dpmpp_2m"] = "dpmpp_2m"
    scheduler: Literal["karras"] = "karras"

    def identity(self) -> str:
        return content_sha256(self)
