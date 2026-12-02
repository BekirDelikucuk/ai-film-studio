"""Tests for bounded, strict storyboard JSON and text validation."""

import pytest
from pydantic import TypeAdapter, ValidationError

from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.json_codec import decode_json, normalize_text


@pytest.mark.parametrize(
    "payload",
    [
        b'{"nested":{"value":1,"value":2}}',
        b'{"value":"\xff"}',
        b'{"value":NaN}',
        b'{"value":Infinity}',
        b'{"value":-Infinity}',
        b'{"value":1e999}',
        b'{"value":"\\ud800"}',
        b'{"value":}',
        b"[" * 1100 + b"]" * 1100,
    ],
)
def test_reject_invalid_json(payload: bytes) -> None:
    with pytest.raises(CreativeValidationError):
        decode_json(payload)


def test_enforce_byte_limit() -> None:
    raw = '"\u00e9"'.encode()
    assert decode_json(raw, max_bytes=4) == "\u00e9"
    with pytest.raises(CreativeValidationError):
        decode_json(raw, max_bytes=3)


def test_preserve_numeric_types_for_strict_domain_fields() -> None:
    validator = TypeAdapter(int)
    for raw in (b"true", b"1.0"):
        with pytest.raises(ValidationError):
            validator.validate_python(decode_json(raw), strict=True)
    assert validator.validate_python(decode_json(b"1"), strict=True) == 1


def test_normalize_prose() -> None:
    assert normalize_text("  Cafe\u0301\nsecond\tline  ") == "Caf\u00e9\nsecond\tline"


@pytest.mark.parametrize("value", ["a\x00b", "a\x1bb", "a\x85b", "a\ud800b", "\x00text"])
def test_reject_unsupported_text_characters(value: str) -> None:
    with pytest.raises(CreativeValidationError):
        normalize_text(value)
