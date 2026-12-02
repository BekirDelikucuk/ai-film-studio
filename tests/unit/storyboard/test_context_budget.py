"""Verify UTF-8 context accounting at the exact admission boundary."""

import json
from importlib import import_module

import pytest

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationMessage,
    GenerationOptions,
)
from ai_film_studio.storyboard.domain.errors import ContextCapacityError, CreativeValidationError


def policy():
    return import_module("ai_film_studio.storyboard.application.context_budget")


def options(outputs: int) -> GenerationOptions:
    return GenerationOptions(
        num_ctx=4096, num_predict=outputs, temperature=0.2, seed=42, keep_alive_seconds=120
    )


@pytest.mark.parametrize(("outputs", "capacity"), [(1024, 2560), (512, 3072)])
def test_stage_reservations(outputs: int, capacity: int) -> None:
    result = policy().assess_context(
        (GenerationMessage(role="user", content="Story"),), {"type": "object"}, options(outputs)
    )
    assert result.input_budget == capacity
    assert result.output_reserve == outputs
    assert result.safety_margin == 512


def test_counts_message_framing_and_schema_once_as_utf8() -> None:
    messages = (
        GenerationMessage(role="system", content="Write."),
        GenerationMessage(role="user", content="Caf\u00e9"),
    )
    schema = {"type": "object", "properties": {"title": {"type": "string"}}}

    def text_bytes(value: object) -> int:
        return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    expected = text_bytes([message.model_dump() for message in messages]) + text_bytes(schema)
    assert policy().assess_context(messages, schema, options(1024)).estimated_input == expected


def test_exact_boundary_and_overflow_do_not_truncate() -> None:
    schema = {"type": "object"}
    messages = (GenerationMessage(role="user", content="x"),)
    baseline = policy().assess_context(messages, schema, options(1024))
    content = "x" * (baseline.input_budget - baseline.estimated_input + 1)
    admitted = (GenerationMessage(role="user", content=content),)
    exact = policy().assess_context(admitted, schema, options(1024))
    assert exact.estimated_input == exact.input_budget
    with pytest.raises(ContextCapacityError, match="2561.*2560"):
        policy().assess_context(
            (GenerationMessage(role="user", content=content + "x"),), schema, options(1024)
        )


@pytest.mark.parametrize("margin", [0, -1, True])
def test_safety_reservation_requires_a_positive_integer(margin: int) -> None:
    with pytest.raises(ContextCapacityError, match="positive integer"):
        policy().assess_context((), {"type": "object"}, options(1024), safety_margin=margin)


@pytest.mark.parametrize("schema", [{"value": float("nan")}, {"value": "\ud800"}])
def test_unserializable_context_data_is_rejected(schema: dict[str, object]) -> None:
    with pytest.raises(CreativeValidationError, match="strict UTF-8 JSON"):
        policy().assess_context((), schema, options(1024))
