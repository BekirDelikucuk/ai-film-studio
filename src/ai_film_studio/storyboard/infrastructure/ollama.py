"""Local Ollama discovery and loaded-model inspection."""

from typing import Literal, TypeVar

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ai_film_studio.storyboard.application.provider_ports import (
    MAX_RESPONSE_BYTES,
    GenerationRequest,
    GenerationResponse,
    LoadedModel,
    ModelIdentity,
    ModelName,
    ShortLabel,
)
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    ModelIdentityMismatch,
    ModelUnavailable,
    ProviderProtocolError,
    ProviderStateUncertain,
    ProviderTimeout,
    ProviderUnavailable,
    ResponseTooLarge,
)
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.domain.validation import Sha256
from ai_film_studio.storyboard.infrastructure.ollama_response import parse_chat_response
from ai_film_studio.storyboard.infrastructure.ollama_transport import OllamaChatTransport


class _Envelope(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")


class _Version(_Envelope):
    version: ShortLabel


class _Model(_Envelope):
    name: ModelName
    digest: Sha256


class _ModelList(_Envelope):
    models: list[_Model] = Field(max_length=128)


class _Details(_Envelope):
    quantization_level: ShortLabel


class _Show(_Envelope):
    details: _Details


_EnvelopeType = TypeVar("_EnvelopeType", bound=_Envelope)
_DiscoveryRoute = Literal["/api/version", "/api/tags", "/api/show", "/api/ps"]


class OllamaDiscovery:
    """Read installed model metadata without starting inference or loading weights."""

    def __init__(
        self, settings: StoryboardSettings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = StoryboardSettings.model_validate(settings)
        self._http = OllamaChatTransport(self._settings, transport=transport)

    async def discover_model(self, model_name: str, expected_digest: str) -> ModelIdentity:
        if model_name != self._settings.model or expected_digest != self._settings.model_digest:
            raise ModelIdentityMismatch("Requested model identity does not match configuration.")
        version = await self._inspect("GET", "/api/version", _Version)
        tags = await self._inspect("GET", "/api/tags", _ModelList)
        matches = [entry for entry in tags.models if entry.name == model_name]
        if not matches:
            raise ModelUnavailable("The configured model is not installed in local Ollama.")
        if len(matches) != 1:
            raise ProviderProtocolError(
                "Ollama reported duplicate entries for the configured model."
            )
        if matches[0].digest != expected_digest:
            raise ModelIdentityMismatch("The installed model digest does not match configuration.")
        details = await self._inspect("POST", "/api/show", _Show, payload={"model": model_name})
        return ModelIdentity(
            provider_name="ollama",
            provider_version=version.version,
            model_name=model_name,
            model_digest=matches[0].digest,
            quantization=details.details.quantization_level,
        )

    async def list_loaded_models(self) -> tuple[LoadedModel, ...]:
        residency = await self._inspect("GET", "/api/ps", _ModelList)
        return tuple(
            LoadedModel(model_name=entry.name, model_digest=entry.digest)
            for entry in residency.models
        )

    async def _inspect(
        self,
        method: Literal["GET", "POST"],
        route: _DiscoveryRoute,
        envelope: type[_EnvelopeType],
        *,
        payload: dict[str, object] | None = None,
    ) -> _EnvelopeType:
        status, content = await self._http.exchange(
            method,
            route,
            payload=payload,
            deadline_seconds=self._settings.discovery_deadline_seconds,
            max_bytes=MAX_RESPONSE_BYTES,
        )
        if status == 404 and route == "/api/show":
            raise ModelUnavailable("The configured model is unavailable to Ollama.")
        if status != 200:
            raise ProviderProtocolError(
                f"Ollama discovery returned unexpected HTTP status {status}."
            )
        try:
            return envelope.model_validate(decode_json(content, max_bytes=MAX_RESPONSE_BYTES))
        except (CreativeValidationError, ValidationError) as exc:
            raise ProviderProtocolError("Ollama returned invalid discovery metadata.") from exc

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        """Send a bounded request and retain uncertain server state on transport failure."""
        try:
            content = await self._http.chat(request)
        except (
            ProviderTimeout,
            ProviderUnavailable,
            ProviderProtocolError,
            ResponseTooLarge,
        ) as exc:
            raise ProviderStateUncertain(
                "Ollama generation ended without verified completion. Check the provider state."
            ) from exc
        return parse_chat_response(content, max_output_bytes=request.max_output_bytes)

    async def unload_model(self, model: ModelIdentity) -> None:
        """Request unloading of the verified configured model only."""
        if (
            model.provider_name != "ollama"
            or model.model_name != self._settings.model
            or model.model_digest != self._settings.model_digest
        ):
            raise ModelIdentityMismatch("Unload identity does not match the configured model.")
        status, content = await self._http.exchange(
            "POST",
            "/api/generate",
            payload={"model": model.model_name, "keep_alive": 0, "stream": False},
            deadline_seconds=self._settings.unload_deadline_seconds,
            max_bytes=MAX_RESPONSE_BYTES,
        )
        if status != 200:
            raise ProviderProtocolError(f"Ollama unload returned unexpected HTTP status {status}.")
        try:
            result = decode_json(content)
        except CreativeValidationError as exc:
            raise ProviderProtocolError("Ollama returned invalid unload metadata.") from exc
        if not isinstance(result, dict) or result.get("done") is not True:
            raise ProviderProtocolError("Ollama did not confirm the unload request completed.")
