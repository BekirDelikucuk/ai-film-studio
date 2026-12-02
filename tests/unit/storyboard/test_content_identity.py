"""Reference vectors for canonical storyboard content and request identities."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from importlib import import_module

import pytest

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationOptions,
    GenerationRequest,
)
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError


def identity():
    return import_module("ai_film_studio.storyboard.application.content_identity")


def test_unicode_order_arrays_null_and_numeric_types_are_canonical() -> None:
    value = {"z": [1.0, 1, None], "a": "Cafe\u0301"}
    canonical = identity().canonical_json
    assert canonical(value) == '{"a":"Caf\u00e9","z":[1.0,1,null]}'.encode()
    assert canonical(value) == canonical({"a": "Caf\u00e9", "z": [1.0, 1, None]})
    assert canonical(value) != canonical({"a": "Caf\u00e9", "z": [1, 1.0, None]})
    with pytest.raises(CreativeValidationError):
        canonical({"x": float("nan")})


def test_timezone_aware_values_are_serialized_in_utc() -> None:
    value = datetime(2026, 12, 2, 15, tzinfo=timezone(timedelta(hours=3)))
    assert identity().canonical_json({"when": value}) == b'{"when":"2026-12-02T12:00:00Z"}'
    with pytest.raises(CreativeValidationError):
        identity().canonical_json({"when": value.replace(tzinfo=None)})


def test_negative_zero_options_normalize() -> None:
    options = GenerationOptions(
        num_ctx=4096, num_predict=512, temperature=-0.0, seed=42, keep_alive_seconds=120
    )
    assert b'"temperature":0.0' in identity().canonical_json(options)


def test_request_hash_tracks_feedback_without_execution_identity() -> None:
    request = GenerationRequest.model_validate(
        {
            "stage_id": "outline",
            "execution_id": "exec-" + "a" * 32,
            "model_name": "local-model",
            "expected_model_digest": "a" * 64,
            "prompt_template_version": "outline-1.0",
            "messages": [{"role": "user", "content": "Outline."}],
            "output_schema": {"type": "object"},
            "options": {
                "num_ctx": 4096,
                "num_predict": 512,
                "temperature": 0.2,
                "seed": 42,
                "keep_alive_seconds": 120,
            },
            "deadline_seconds": 180,
        }
    )
    fingerprint = identity().request_sha256
    assert fingerprint(request) == fingerprint(
        request.model_copy(update={"execution_id": "exec-" + "b" * 32})
    )
    edited = GenerationRequest.model_validate(
        {
            **request.model_dump(),
            "messages": [{"role": "user", "content": "Correct the outline."}],
        }
    )
    assert fingerprint(request) != fingerprint(edited)


def test_validated_defaults_and_raw_file_bytes_have_separate_identities() -> None:
    data = {
        "schema_version": "1.0",
        "episode_id": "pilot",
        "title": "Signal",
        "premise": "A signal.",
        "genre": "Drama",
        "tone": "Tense",
        "language": "en",
        "target_duration_frames": 120,
        "target_shot_count": 1,
    }
    implicit = EpisodeBrief.model_validate(data)
    explicit = EpisodeBrief.model_validate(
        {
            **data,
            "visual_style": "photorealistic cinematic",
            "creative_constraints": [],
        }
    )
    canonical = identity()
    assert canonical.content_sha256(implicit) == canonical.content_sha256(explicit)
    raw = (explicit.model_dump_json(indent=2) + "\n").encode()
    assert sha256(raw).hexdigest() != canonical.content_sha256(explicit)


@pytest.mark.parametrize("value", [{1: "x"}, {"é": "x", "é": "y"}])
def test_canonical_encoder_rejects_ambiguous_object_keys(value: object) -> None:
    with pytest.raises(CreativeValidationError):
        identity().canonical_json(value)
