"""Conservative context admission for structured local generation."""

import json
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationMessage,
    GenerationOptions,
)
from ai_film_studio.storyboard.domain.errors import ContextCapacityError, CreativeValidationError


@dataclass(frozen=True, slots=True)
class ContextEstimate:
    """Byte-based estimate and separate input, output, and template reservations."""

    estimated_input: int
    input_budget: int
    output_reserve: int
    safety_margin: int


def assess_context(
    messages: Sequence[GenerationMessage],
    schema: dict[str, JsonValue],
    options: GenerationOptions,
    *,
    safety_margin: int = 512,
) -> ContextEstimate:
    """Reject requests larger than the admitted input budget without modifying them."""
    if type(safety_margin) is not int or safety_margin < 1:
        raise ContextCapacityError("Context safety margin must be a positive integer.")
    input_budget = options.num_ctx - options.num_predict - safety_margin
    try:
        estimated_input = _compact_utf8_size(
            [message.model_dump() for message in messages]
        ) + _compact_utf8_size(schema)
    except (TypeError, ValueError, RecursionError) as exc:
        raise CreativeValidationError(
            "Context data cannot be represented as strict UTF-8 JSON."
        ) from exc
    if estimated_input > input_budget:
        raise ContextCapacityError(
            f"Request needs {estimated_input} estimated input units, but only {input_budget} "
            "are available after output and safety reservations. Reduce the source context "
            "or split the request into smaller groups."
        )
    return ContextEstimate(estimated_input, input_budget, options.num_predict, safety_margin)


def _compact_utf8_size(value: object) -> int:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return len(text.encode("utf-8"))
