"""Canonical storyboard bytes and distinct effective request identities."""

import json
import unicodedata
from datetime import UTC, datetime
from hashlib import sha256

from pydantic import BaseModel

from ai_film_studio.storyboard.application.provider_ports import GenerationRequest
from ai_film_studio.storyboard.domain.errors import CreativeValidationError


def _normalize(value: object) -> object:
    if isinstance(value, BaseModel):
        return _normalize(value.model_dump(mode="python"))
    if isinstance(value, datetime):
        if value.utcoffset() is None:
            raise ValueError("Canonical timestamps must have a timezone.")
        return value.astimezone(UTC).isoformat().removesuffix("+00:00") + "Z"
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, dict):
        result: dict[str, object] = {}
        for key, entry in value.items():
            if not isinstance(key, str):
                raise ValueError("Canonical object keys must be strings.")
            normalized_key = unicodedata.normalize("NFC", key)
            if normalized_key in result:
                raise ValueError("Canonical object keys collide after normalization.")
            result[normalized_key] = _normalize(entry)
        return result
    if isinstance(value, (tuple, list)):
        return [_normalize(item) for item in value]
    return value


def canonical_json(value: object) -> bytes:
    """Serialize validated content as version 1.0 canonical UTF-8 JSON."""
    try:
        return json.dumps(
            _normalize(value),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise CreativeValidationError("Value cannot be canonically serialized.") from exc


def content_sha256(value: object) -> str:
    """Hash canonical content, independent of raw file encoding and layout."""
    return sha256(canonical_json(value)).hexdigest()


def request_sha256(request: GenerationRequest) -> str:
    """Identify effective model inputs, including any correction in the messages."""
    effective = request.model_dump(
        exclude={
            "stage_id",
            "execution_id",
            "deadline_seconds",
            "max_response_bytes",
            "max_output_bytes",
        }
    )
    try:
        payload = json.dumps(
            effective, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise CreativeValidationError(
            "Effective request cannot be serialized as UTF-8 JSON."
        ) from exc
    return sha256(payload).hexdigest()
