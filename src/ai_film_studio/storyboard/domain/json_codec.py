"""Bounded JSON decoding and text normalization for storyboard contracts."""

import json
import math
import re
import unicodedata

from ai_film_studio.storyboard.domain.errors import CreativeValidationError

MAX_DOCUMENT_BYTES = 262_144
_SURROGATE = re.compile(r"[\ud800-\udfff]")


def decode_json(payload: bytes, *, max_bytes: int = MAX_DOCUMENT_BYTES) -> object:
    """Decode strict UTF-8 JSON while preserving native scalar types."""
    if len(payload) > max_bytes:
        raise CreativeValidationError(f"JSON exceeds the {max_bytes}-byte limit.")
    try:
        value: object = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_float=_finite_float,
            parse_constant=_reject_constant,
        )
    except UnicodeDecodeError as exc:
        raise CreativeValidationError("JSON must use valid UTF-8.") from exc
    except (ValueError, RecursionError) as exc:
        raise CreativeValidationError("JSON contains invalid syntax, numbers, or nesting.") from exc
    _validate_unicode_scalars(value)
    return value


def normalize_text(value: str) -> str:
    """Normalize prose while preserving supported internal whitespace."""
    for character in value:
        if character not in "\t\n\r" and unicodedata.category(character) in {"Cc", "Cs"}:
            raise CreativeValidationError(
                "Text contains an unsupported control or surrogate character."
            )
    return unicodedata.normalize("NFC", value).strip()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise CreativeValidationError("JSON contains a duplicate object key.")
        result[key] = value
    return result


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        _reject_constant(text)
    return value


def _reject_constant(_text: str) -> None:
    raise CreativeValidationError("JSON numbers must be finite.")


def _validate_unicode_scalars(value: object) -> None:
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str) and _SURROGATE.search(item):
            raise CreativeValidationError("JSON contains an unpaired Unicode surrogate.")
        if isinstance(item, dict):
            pending.extend(item)
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
