"""Validate the Ollama completion envelope and its untrusted structured JSON."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai_film_studio.storyboard.application.provider_ports import (
    MAX_OUTPUT_BYTES,
    GenerationResponse,
    ShortLabel,
)
from ai_film_studio.storyboard.domain.errors import (
    CompletedResponseProtocolError,
    CompletedResponseTooLarge,
    CreativeValidationError,
    IncompleteGeneration,
    InvalidStructuredOutput,
    ProviderProtocolError,
    ProviderStateUncertain,
)
from ai_film_studio.storyboard.domain.json_codec import decode_json


class _Completion(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    role: Literal["assistant"]
    content: str
    tool_calls: list[object] = Field(default_factory=list, max_length=0)


class _Envelope(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")

    message: _Completion
    total_duration: int | None = Field(default=None, ge=0)
    load_duration: int | None = Field(default=None, ge=0)
    prompt_eval_count: int | None = Field(default=None, ge=0)
    prompt_eval_duration: int | None = Field(default=None, ge=0)
    eval_count: int | None = Field(default=None, ge=0)
    eval_duration: int | None = Field(default=None, ge=0)
    done_reason: ShortLabel


def parse_chat_response(
    payload: bytes, *, max_output_bytes: int = MAX_OUTPUT_BYTES
) -> GenerationResponse:
    """Accept only a confirmed terminal response with a valid JSON object payload."""
    try:
        document = decode_json(payload, max_bytes=1_048_576)
    except CreativeValidationError as exc:
        raise ProviderStateUncertain("Could not verify the Ollama completion envelope.") from exc
    if not isinstance(document, dict) or document.get("done") is not True:
        raise ProviderStateUncertain("Ollama did not confirm completed execution.")
    reason = document.get("done_reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ProviderStateUncertain("Ollama did not report a completion reason.")
    if reason != "stop":
        if reason == "length":
            message = document.get("message")
            partial = message.get("content") if isinstance(message, dict) else None
            raise IncompleteGeneration(
                "Ollama reached the length limit before completing output.",
                content=partial.encode("utf-8")[:max_output_bytes]
                if isinstance(partial, str)
                else b"",
            )
        raise ProviderProtocolError("Ollama reported an unsupported completion reason.")
    try:
        envelope = _Envelope.model_validate(document)
    except ValidationError as exc:
        raise CompletedResponseProtocolError(
            "Ollama returned invalid completion metadata."
        ) from exc
    content = envelope.message.content.encode("utf-8")
    if len(content) > max_output_bytes:
        raise CompletedResponseTooLarge(
            "Completed Ollama structured output exceeds its byte limit."
        )
    try:
        parsed = decode_json(content, max_bytes=max_output_bytes)
    except CreativeValidationError as exc:
        raise InvalidStructuredOutput(
            "Completed Ollama output is not valid JSON.", content=content
        ) from exc
    if not isinstance(parsed, dict):
        raise InvalidStructuredOutput(
            "Completed Ollama output must be a JSON object.", content=content
        )
    return GenerationResponse(
        content=content,
        done_reason=envelope.done_reason,
        total_duration_ns=envelope.total_duration,
        load_duration_ns=envelope.load_duration,
        prompt_eval_count=envelope.prompt_eval_count,
        prompt_eval_duration_ns=envelope.prompt_eval_duration,
        eval_count=envelope.eval_count,
        eval_duration_ns=envelope.eval_duration,
    )
