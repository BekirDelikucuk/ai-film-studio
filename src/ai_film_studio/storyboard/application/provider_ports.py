"""Provider-neutral types and the asynchronous local language model port."""

import json
from enum import StrEnum
from typing import Annotated, Literal, Protocol

from pydantic import BeforeValidator, Field, JsonValue, StringConstraints, field_validator

from ai_film_studio.storyboard.config import OutputTokens, Temperature
from ai_film_studio.storyboard.domain.validation import (
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)

MAX_RESPONSE_BYTES = 1_048_576
MAX_OUTPUT_BYTES = 32_768
ExecutionId = Annotated[
    str, StringConstraints(pattern=r"^exec-[a-f0-9]{32}$", min_length=37, max_length=37)
]
ShortLabel = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"\S")]
ModelName = Annotated[str, StringConstraints(min_length=1, max_length=160, pattern=r"\S")]


class ProviderFailureKind(StrEnum):
    """Operational categories for retry, cleanup, and reporting decisions."""

    INVALID_REQUEST = "invalid_request"
    CONTEXT_BUDGET_EXCEEDED = "context_budget_exceeded"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    MODEL_UNAVAILABLE = "model_unavailable"
    MODEL_IDENTITY_MISMATCH = "model_identity_mismatch"
    PROVIDER_PROTOCOL_ERROR = "provider_protocol_error"
    RESPONSE_SIZE_EXCEEDED = "response_size_exceeded"
    INVALID_STRUCTURED_OUTPUT = "invalid_structured_output"
    INCOMPLETE_GENERATION = "incomplete_generation"
    RETRY_EXHAUSTED = "retry_exhausted"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_STATE_UNCERTAIN = "provider_state_uncertain"
    RESOURCE_BUSY = "resource_busy"
    RESOURCE_CLEANUP_FAILURE = "resource_cleanup_failure"
    CANCELLED = "cancelled"


class GenerationOptions(StoryboardDocument):
    """Effective model settings with the bounds of the generation-options schema."""

    num_ctx: int = Field(ge=4096, le=4096)
    num_predict: OutputTokens
    temperature: Temperature = Field(allow_inf_nan=False)
    seed: int = Field(ge=0, le=2147483647)
    keep_alive_seconds: int = Field(ge=0, le=120)

    @field_validator("temperature")
    @classmethod
    def normalize_negative_zero(cls, value: float) -> float:
        return 0.0 if value == 0 else value


class ModelIdentity(StoryboardDocument):
    """An installed model and the provider version that reported it."""

    provider_name: ShortLabel
    provider_version: ShortLabel
    model_name: ModelName
    model_digest: Sha256
    quantization: ShortLabel | None = None


class LoadedModel(StoryboardDocument):
    """Identity reported for one currently resident model."""

    model_name: ModelName
    model_digest: Sha256


class GenerationMessage(StoryboardDocument):
    """One ordered instruction, user input, or prior assistant response."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class GenerationRequest(StoryboardDocument):
    """One bounded structured generation operation."""

    stage_id: SafeIdentifier
    execution_id: ExecutionId
    model_name: ModelName
    expected_model_digest: Sha256
    prompt_template_version: ShortLabel
    messages: Annotated[
        tuple[GenerationMessage, ...], Field(min_length=1), BeforeValidator(freeze_array)
    ]
    output_schema: dict[str, JsonValue] = Field(min_length=1)
    options: GenerationOptions
    max_response_bytes: int = Field(default=MAX_RESPONSE_BYTES, ge=1, le=MAX_RESPONSE_BYTES)
    max_output_bytes: int = Field(default=MAX_OUTPUT_BYTES, ge=1, le=MAX_OUTPUT_BYTES)
    deadline_seconds: float = Field(gt=0, le=180, allow_inf_nan=False)

    @field_validator("output_schema")
    @classmethod
    def validate_finite_schema(cls, schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
        try:
            json.dumps(schema, allow_nan=False, ensure_ascii=False).encode("utf-8")
        except ValueError as exc:
            raise ValueError("Output schema must be representable as strict UTF-8 JSON.") from exc
        return schema


class GenerationResponse(StoryboardDocument):
    """Untrusted structured content and optional provider metrics with explicit units."""

    content: bytes = Field(max_length=MAX_OUTPUT_BYTES)
    done_reason: ShortLabel
    total_duration_ns: int | None = Field(default=None, ge=0)
    load_duration_ns: int | None = Field(default=None, ge=0)
    prompt_eval_count: int | None = Field(default=None, ge=0)
    prompt_eval_duration_ns: int | None = Field(default=None, ge=0)
    eval_count: int | None = Field(default=None, ge=0)
    eval_duration_ns: int | None = Field(default=None, ge=0)


class LanguageModelProvider(Protocol):
    """Model-independent discovery, generation, residency and cleanup operations."""

    async def discover_model(self, model_name: str, expected_digest: str) -> ModelIdentity: ...

    async def generate(self, request: GenerationRequest) -> GenerationResponse: ...

    async def list_loaded_models(self) -> tuple[LoadedModel, ...]: ...

    async def unload_model(self, model: ModelIdentity) -> None: ...
